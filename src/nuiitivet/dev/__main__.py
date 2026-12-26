"""Entry point for ``python -m nuiitivet.dev`` — run apps and inspect them live.

Subcommands::

    python -m nuiitivet.dev run path/to/app.py     # launch with hot reload
    python -m nuiitivet.dev path/to/app.py          # same (run is the default)
    python -m nuiitivet.dev run --module yourpkg.app  # dotted module name
    python -m nuiitivet.dev run app.py -- --png out.png  # arguments for the app
    python -m nuiitivet.dev status                  # is the app up & healthy?
    python -m nuiitivet.dev describe-tree           # dump the running app's tree
    python -m nuiitivet.dev describe-state          # dump the running app's State values
    python -m nuiitivet.dev see-comments            # dump what the human pointed at and wrote
    python -m nuiitivet.dev answer-comments 2 done "widened to 240"  # answer on the mark
    python -m nuiitivet.dev wait-comments           # one line per Send the human presses
    python -m nuiitivet.dev reload-log              # dump recent hot-reload events
    python -m nuiitivet.dev interaction-log          # dump the human's recent UI actions
    python -m nuiitivet.dev runtime-log             # dump recent log output & exceptions
    python -m nuiitivet.dev screenshot -o out.png   # screenshot the running app
    python -m nuiitivet.dev screenshot --key save   # ...or just one widget
    python -m nuiitivet.dev click --label increment # click a widget by identifier
    python -m nuiitivet.dev scroll --key feed --dy 5 # wheel a region (notches, ~20px)
    python -m nuiitivet.dev scroll-into-view --key row-42 # reveal a widget
    python -m nuiitivet.dev type "hello"            # type into the focused widget
    python -m nuiitivet.dev key enter --mod accel   # press a key (with modifiers)
    python -m nuiitivet.dev wait-for --label Done    # wait for a tree condition
    python -m nuiitivet.dev snapshot                 # write the screen's state for a restart
    python -m nuiitivet.dev restart                  # restart the app and restore the snapshot
    python -m nuiitivet.dev restart --fresh          # restart the app clean
    python -m nuiitivet.dev describe-tree --window 2 # address a secondary window
    python -m nuiitivet.dev mcp                      # serve the bridge as MCP tools

``run`` imports the user's app module under its real name (never ``__main__``,
so importing it does not run ``main()``), installs a dev session, calls the
entry once, then drives the event loop with file watching and the dev bridge
enabled. It also gives the app its own ``sys.argv`` -- its path plus anything
after a ``--`` separator -- so an entry that parses arguments does not see the
runner's. ``describe-tree`` / ``screenshot`` (perception) and ``click`` /
``scroll`` / ``type`` / ``key`` (action) are bridge clients: they talk to an
already-running ``run`` process over localhost, and each takes ``--window`` to
address one of the ids ``status`` lists, so a multi-window app is reachable past
its main window. ``mcp`` serves those same primitives as MCP tools over stdio for
MCP hosts.
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Optional, Sequence

from .bridge import LOOPBACK_HOST, DevBridge, dev_directory
from .client import BridgeClient, BridgeNotFoundError
from .controller import HotReloadController
from .interaction import InteractionJournal, InteractionRecorder, window_identity
from .journal import ReloadJournal
from .layout_edit_mode import LayoutEditMode
from .loader import find_discovery_root, load_app_module, project_root_of, resolve_entry
from .runtime_capture import RuntimeLogCapture
from .runtime_journal import RuntimeJournal
from .comment_mode import CommentMode
from .comments import Comments
from .restart import HandlerWrites, Restarter, relaunch, report_lines, take_restore_request, wait_for_previous
from .session import DevSession, set_dev_session
from .startup_calls import StartupCalls
from .slow_calls import SlowCallReporter
from .source_edit import EditLog
from .source_jump import SourceJump
from . import editor, source

# Subcommands that may appear as the first token. Anything else is treated as a
# ``run`` target so ``python -m nuiitivet.dev app.py`` keeps working.
_SUBCOMMANDS = frozenset(
    {
        "run",
        "status",
        "screenshot",
        "describe-tree",
        "describe-state",
        "see-comments",
        "answer-comments",
        "wait-comments",
        "reload-log",
        "interaction-log",
        "click",
        "scroll",
        "scroll-into-view",
        "type",
        "key",
        "wait-for",
        "snapshot",
        "restart",
        "runtime-log",
        "profile",
        "mcp",
    }
)


_WINDOW_HELP = "Address the open window with this id (from 'status'; default: the main window)."


def _add_window_arg(parser: argparse.ArgumentParser) -> None:
    """Give ``parser`` the ``--window`` selector its client method already takes.

    Every layer under the CLI addresses a window by the id ``status`` lists, so
    the subcommands that reach a window carry the same flag; omitting it keeps
    the main window, and an id no window answers to fails rather than falling
    back to it.
    """
    parser.add_argument("--window", type=int, default=None, metavar="ID", help=_WINDOW_HELP)


def _add_mod_arg(parser: argparse.ArgumentParser) -> None:
    """Give ``parser`` the repeatable ``--mod`` flag: the modifier keys held with its input."""
    parser.add_argument(
        "--mod",
        action="append",
        default=[],
        metavar="MODIFIER",
        help="Modifier to hold (repeatable): shift, ctrl, alt, meta, accel.",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m nuiitivet.dev",
        description="Run a nuiitivet app with hot reload, or inspect a running one.",
    )
    subparsers = parser.add_subparsers(dest="command")

    run = subparsers.add_parser(
        "run",
        help="Run an app with in-process hot reload.",
        description=(
            "Run an app with in-process hot reload. Arguments after a '--' separator "
            "become the app's own sys.argv: python -m nuiitivet.dev run app.py -- --png out.png"
        ),
    )
    # Filled in by _parse_args from whatever followed a '--'.
    run.set_defaults(app_args=[])
    run.add_argument(
        "target",
        help="Path to the app file (e.g. app.py), or a dotted module name with --module.",
    )
    run.add_argument(
        "--module",
        action="store_true",
        help="Treat 'target' as a dotted module name (yourpkg.app) instead of a file path.",
    )
    run.add_argument(
        "--entry",
        default="main",
        help="Name of the entry function to call (default: main).",
    )
    run.add_argument(
        "--poll-interval",
        type=float,
        default=0.4,
        help="File-watch poll interval in seconds (default: 0.4).",
    )
    run.add_argument(
        "--editor",
        help=(
            "Where Ctrl+Shift+Click opens the code that built a widget (default: vscode). "
            "Either 'vscode' or your editor's URL scheme as a template carrying "
            '{file} and {line}, e.g. "cursor://file{file}:{line}:1". The path is '
            "made absolute and percent-encoded for you."
        ),
    )

    subparsers.add_parser(
        "status",
        help="Print a cheap liveness/health snapshot of the running app as JSON.",
    )

    describe_tree = subparsers.add_parser(
        "describe-tree", help="Print the widget tree the running app has on screen as JSON."
    )
    _add_window_arg(describe_tree)

    describe_state = subparsers.add_parser(
        "describe-state", help="Print the running app's State values as JSON."
    )
    describe_state.add_argument(
        "--include-animations",
        action="store_true",
        help="Also report Animatable state, which is filtered out by default.",
    )
    _add_window_arg(describe_state)

    subparsers.add_parser(
        "see-comments",
        help="Print what the human marked in the running app's comment mode, as JSON.",
    )

    answer_comments = subparsers.add_parser(
        "answer-comments",
        help="Write an answer on one comment, for the human to read on its mark.",
    )
    answer_comments.add_argument("index", type=int, help="The comment's number, as see-comments reports it.")
    answer_comments.add_argument("outcome", choices=("done", "refused", "question"))
    wait_comments = subparsers.add_parser(
        "wait-comments",
        help="Print one line each time the human presses Send in comment mode; runs until the app stops.",
    )
    wait_comments.add_argument(
        "--since",
        type=int,
        default=None,
        metavar="SENT",
        help="The 'sent' last seen; a Send after it prints at once. Default: the next Send.",
    )
    wait_comments.add_argument(
        "--timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="How long each wait on the bridge lasts before it is renewed (default 300).",
    )
    wait_comments.add_argument("--once", action="store_true", help="Exit after the first line.")
    answer_comments.add_argument(
        "text", nargs="?", default="", help="One short line: the reason for a refusal, the question itself."
    )

    reload_log = subparsers.add_parser(
        "reload-log", help="Print the running app's recent hot-reload events as JSON."
    )
    reload_log.add_argument(
        "-n",
        "--limit",
        type=int,
        default=None,
        help="Return only the newest N events (default: all retained).",
    )

    interaction_log = subparsers.add_parser(
        "interaction-log", help="Print the human's recent UI actions in the running app as JSON."
    )
    interaction_log.add_argument(
        "-n",
        "--limit",
        type=int,
        default=None,
        help="Return only the newest N events (default: all retained).",
    )

    runtime_log = subparsers.add_parser(
        "runtime-log",
        help="Print the running app's recent log output and uncaught exceptions as JSON.",
    )
    runtime_log.add_argument(
        "-n",
        "--limit",
        type=int,
        default=None,
        help="Return only the newest N events (default: all retained).",
    )
    runtime_log.add_argument(
        "--verbose",
        choices=("on", "off"),
        default=None,
        help=(
            "Set verbose capture and exit (does not print the log). 'on' records "
            "every repeated failure; 'off' restores the de-duplicated default."
        ),
    )

    profile = subparsers.add_parser(
        "profile",
        help="Record rebuild/repaint counters and frame timings in the running app.",
    )
    profile.add_argument(
        "action",
        choices=("start", "stop", "status"),
        help=(
            "'start' begins recording, 'stop' ends it and prints the report as "
            "JSON, 'status' prints whether a recording is active."
        ),
    )

    shot = subparsers.add_parser(
        "screenshot", help="Save a PNG of the running app's widget tree (not the window)."
    )
    shot.add_argument(
        "-o",
        "--output",
        default="screenshot.png",
        help="Where to write the PNG (default: screenshot.png; '-' for stdout).",
    )
    scope = shot.add_mutually_exclusive_group()
    scope.add_argument("--key", help="Capture only the widget whose key matches.")
    scope.add_argument("--label", help="Capture only the widget whose label/text/title matches.")
    scope.add_argument(
        "--rect",
        nargs=4,
        type=float,
        metavar=("X", "Y", "W", "H"),
        help="Capture a raw root-coordinate region (never padded).",
    )
    shot.add_argument(
        "--padding",
        type=float,
        default=None,
        metavar="PX",
        help="Logical pixels kept around a --key/--label target (default: 8).",
    )
    _add_window_arg(shot)

    click = subparsers.add_parser("click", help="Click a widget in the running app by key/label.")
    target = click.add_mutually_exclusive_group(required=True)
    target.add_argument("--key", help="Target the widget whose key matches.")
    target.add_argument("--label", help="Target the widget whose label/text/title matches.")
    target.add_argument(
        "--xy",
        nargs=2,
        type=float,
        metavar=("X", "Y"),
        help="Raw root coordinates (fallback; breaks on layout changes).",
    )
    _add_window_arg(click)

    scroll = subparsers.add_parser(
        "scroll", help="Scroll a region in the running app by wheel notches."
    )
    scroll_target = scroll.add_mutually_exclusive_group(required=True)
    scroll_target.add_argument("--key", help="Target the scroll region whose key matches.")
    scroll_target.add_argument(
        "--label", help="Target the scroll region whose label/text/title matches."
    )
    scroll_target.add_argument(
        "--xy",
        nargs=2,
        type=float,
        metavar=("X", "Y"),
        help="Root coordinates over the region (use when it carries no key).",
    )
    scroll.add_argument(
        "--dy",
        type=float,
        default=0.0,
        help="Vertical wheel notches (~20px each); positive scrolls down.",
    )
    scroll.add_argument(
        "--dx",
        type=float,
        default=0.0,
        help="Horizontal wheel notches (~20px each); positive scrolls right.",
    )
    _add_mod_arg(scroll)
    _add_window_arg(scroll)

    into_view = subparsers.add_parser(
        "scroll-into-view", help="Scroll a widget's region(s) until the widget is on screen."
    )
    into_view_target = into_view.add_mutually_exclusive_group(required=True)
    into_view_target.add_argument("--key", help="Reveal the widget whose key matches.")
    into_view_target.add_argument("--label", help="Reveal the widget whose label/text/title matches.")
    into_view.add_argument(
        "--align",
        choices=("nearest", "start", "center", "end"),
        default="nearest",
        help="Where to land the widget in the region (default: nearest).",
    )
    _add_window_arg(into_view)

    typ = subparsers.add_parser("type", help="Type text into the running app's focused widget.")
    typ.add_argument("text", help="The text to type.")
    _add_window_arg(typ)

    key = subparsers.add_parser("key", help="Press a key (e.g. enter, tab, a) in the running app.")
    key.add_argument(
        "name",
        help=(
            "Key name (e.g. enter, tab, escape, a). The editing keys -- backspace, delete, "
            "left, right, home, end -- edit the focused text field; add '--mod shift' to "
            "extend its selection."
        ),
    )
    _add_mod_arg(key)
    _add_window_arg(key)

    wait = subparsers.add_parser(
        "wait-for",
        help="Wait for a tree condition (key/label/text) after an async action.",
    )
    wait.add_argument("--key", help="Wait for the widget whose key matches.")
    wait.add_argument("--label", help="Wait for a widget with this visible label/text/title.")
    wait.add_argument("--text", help="Wait for this substring to appear in a visible identity.")
    wait.add_argument(
        "--absent",
        action="store_true",
        help="Wait for the target to disappear instead of appear (e.g. a spinner).",
    )
    wait.add_argument(
        "--timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="How long to poll before giving up (default 3.0).",
    )
    _add_window_arg(wait)

    subparsers.add_parser(
        "snapshot",
        help="Write the running app's state for 'restart', and print what it left out as JSON.",
    )
    restart = subparsers.add_parser(
        "restart",
        help="Restart the running app in a new process and restore the last snapshot.",
    )
    restart.add_argument("--fresh", action="store_true", help="Start clean; the snapshot stays on disk.")

    subparsers.add_parser(
        "mcp",
        help="Serve the dev bridge as MCP tools over stdio (needs the 'mcp' extra).",
    )

    return parser


def _split_app_args(args: list[str]) -> tuple[list[str], list[str]]:
    """Split a ``run`` command line at the first ``--`` into runner and app arguments.

    Done before argparse rather than through a trailing ``REMAINDER`` positional
    so it survives the implicit-``run`` insertion, and so runner flags after the
    separator (``--entry``, ``--module``) reach the app rather than the runner.
    """
    if "--" not in args:
        return args, []
    sep = args.index("--")
    return args[:sep], args[sep + 1 :]


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or (args[0] not in _SUBCOMMANDS and not (args[0] == "-h" or args[0] == "--help")):
        args = ["run", *args]
    app_args: list[str] = []
    # A restart runs the runner again with the same command line.
    runner_args = list(args)
    # Every other subcommand leaves '--' to argparse.
    if args[0] == "run":
        args, app_args = _split_app_args(args)
    parsed = _build_parser().parse_args(args)
    if parsed.command == "run":
        parsed.app_args = app_args
        parsed.runner_args = runner_args
    return parsed


def _app_argv(args: argparse.Namespace) -> list[str]:
    """The ``sys.argv`` the user's app should see: its path, then its own arguments.

    A dotted ``--module`` target has no path until it is imported, so its name
    stands in as ``argv[0]`` and :func:`_run` swaps in the real ``__file__``.
    """
    head = args.target if args.module else os.path.abspath(args.target)
    return [head, *args.app_args]


def _run(args: argparse.Namespace) -> int:
    wait_for_previous()
    restore = take_restore_request()
    started_in = os.getcwd()
    # Refused before anything process-wide is set, which this return would leave behind.
    if args.editor is not None:
        problem = editor.validate(args.editor)
        if problem is not None:
            print(f"[nuiitivet.dev] --editor: {problem}", file=sys.stderr)
            return 1
        editor.configure(args.editor)
    project_root = project_root_of(args.target, is_module=args.module)
    session = DevSession()
    set_dev_session(session)
    # Before the import: a construction site is known only while its frame runs.
    source.install(project_root)

    # Before the import too, so the warnings of loading the module reach the runtime log.
    runtime_journal = RuntimeJournal()
    runtime_capture = RuntimeLogCapture(runtime_journal)
    runtime_capture.install()
    slow_calls = SlowCallReporter()
    slow_calls.install()
    handler_writes = HandlerWrites()
    handler_writes.install()
    restarter: Optional[Restarter] = None
    again = False
    exit_code = 0

    # Never restored: a module may parse its arguments at import, and a reload imports it again.
    sys.argv = _app_argv(args)
    try:
        loaded = load_app_module(args.target, is_module=args.module)
        # A dotted target can only claim its real path once imported.
        sys.argv[0] = getattr(loaded.module, "__file__", None) or sys.argv[0]
        entry = resolve_entry(loaded.module, args.entry)
        discovery_root = find_discovery_root(loaded.project_root)
        restarter = Restarter(
            dev_directory(discovery_root),
            loaded.project_root,
            handler_writes,
            target=getattr(loaded.module, "__file__", None) or loaded.name,
        )
        pending = restarter.restoring() if restore else None
        startup_calls = StartupCalls(loaded.project_root)

        # App.run() hands the app to the session instead of blocking.
        with startup_calls.at_start():
            entry()

        if not session.attached or session.app is None or session.root_factory is None:
            print(
                f"[nuiitivet.dev] '{loaded.name}.{args.entry}()' did not call App.run(). "
                "Hot reload needs your entry to build an App and call app.run().",
                file=sys.stderr,
            )
            return 1

        app = session.app

        def _build_windows() -> None:
            # Inside the loop, as App.run() builds them; the trees' first build runs at the start too.
            with startup_calls.at_start():
                if pending is None:
                    app._build_windows()
                else:
                    with pending.mounting() as roots:
                        app._build_windows()
                        pending.show(app)
            restarter.started(app)
            if pending is not None:
                for line in report_lines(pending.finish(app, roots)):
                    print(f"[nuiitivet.dev] {line}", file=sys.stderr)

        # The controller reloads the other windows through app.windows.
        host = app._main_window
        journal = ReloadJournal()
        comments = Comments()
        edits = EditLog()
        controller = HotReloadController(
            host,
            loaded.project_root,
            session.root_factory,
            poll_interval=args.poll_interval,
            journal=journal,
            comments=comments,
            edits=edits,
            slow_calls=slow_calls,
            entry=entry,
            startup_calls=startup_calls,
            writes=handler_writes,
        )
        # The journals are shared; each window has its own recorder and modes, so hover state stays per window.
        interaction_journal = InteractionJournal()

        def _instrument_window(win: Any) -> None:
            win._interaction_recorder = InteractionRecorder(interaction_journal)
            win._comment_mode = CommentMode(comments, journal=interaction_journal)
            win._layout_edit_mode = LayoutEditMode(edits, request_reload=controller.request_reload)
            win._source_jump = SourceJump()
            interaction_journal.record_window_opened(window_identity(win))

        def _record_window_closed(win: Any) -> None:
            interaction_journal.record_window_closed(window_identity(win))

        app._instrument_window_hook = _instrument_window
        app._unregister_window_hook = _record_window_closed
        # The windows opened before the hook existed.
        for win in app.windows:
            _instrument_window(win)
        bridge = DevBridge(
            app,
            discovery_root,
            journal=journal,
            interaction_journal=interaction_journal,
            runtime_journal=runtime_journal,
            runtime_capture=runtime_capture,
            comments=comments,
            restarter=restarter,
        )

        print(_watching_line(loaded.name, loaded.project_root), file=sys.stderr)

        from nuiitivet.backends.pyglet.runner import run_app

        controller.install()
        bridge.install()
        bridge.start()
        print(
            f"[nuiitivet.dev] dev bridge listening on {LOOPBACK_HOST}:{bridge.port} "
            "(status / describe-tree / describe-state / see-comments / answer-comments / wait-comments / screenshot / "
            "click / scroll / scroll-into-view / type / key / wait-for / interaction-log / runtime-log / "
            "snapshot / restart).",
            file=sys.stderr,
        )
        error: Optional[BaseException] = None
        try:
            run_app(app, draw_fps=session.draw_fps, renderer=session.renderer, build_windows=_build_windows)
        except BaseException as exc:
            error = exc
        finally:
            bridge.shutdown()
            controller.shutdown()
        again = restarter.ended(error)
        if error is not None and not again:
            raise error
        if error is not None:
            traceback.print_exception(error)
        # The status App.exit() asked for; App.run() returned before the loop, so it cannot raise it.
        exit_code = app.exit_code
    finally:
        handler_writes.shutdown()
        slow_calls.shutdown()
        runtime_capture.shutdown()
        set_dev_session(None)
    if again and restarter is not None and restarter.mode is not None:
        relaunch(args.runner_args, restore=restarter.mode == "restore", cwd=started_in)
    return exit_code


def _watching_line(name: str, project_root: Path) -> str:
    """The startup line that says which saves reload: a data file or a module from elsewhere does not."""
    return (
        f"[nuiitivet.dev] hot reload active for '{name}' (watching {project_root}). "
        "A save reloads a module the app imported from there."
    )


def _status(_args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        status = client.status()
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(status, indent=2))
    return 0


def _describe_tree(args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        tree = client.describe_tree(window=args.window)
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(tree, indent=2))
    return 0


def _see_comments() -> int:
    try:
        client = BridgeClient.discover()
        payload = client.see_comments()
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(payload, indent=2))
    return 0


def _answer_comments(args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        payload = client.answer_comments([{"index": args.index, "outcome": args.outcome, "text": args.text}])
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(payload, indent=2))
    return 0


def _wait_comments(args: argparse.Namespace) -> int:
    """Print one JSON line per Send, renewing the wait on each timeout, until the bridge goes away."""
    import json

    try:
        client = BridgeClient.discover()
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    since = args.since
    while True:
        try:
            result = client.wait_comments(since=since, timeout=args.timeout)
        except (BridgeNotFoundError, OSError, RuntimeError) as exc:
            print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
            return 1
        since = result["sent"]
        if not result["satisfied"]:
            continue
        print(json.dumps(result), flush=True)
        if args.once:
            return 0


def _describe_state(args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        state = client.describe_state(
            include_animations=args.include_animations, window=args.window
        )
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(state, indent=2))
    return 0


def _reload_log(args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        events = client.reload_log(limit=args.limit)
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(events, indent=2))
    return 0


def _interaction_log(args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        events = client.interaction_log(limit=args.limit)
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    import json

    print(json.dumps(events, indent=2))
    return 0


def _runtime_log(args: argparse.Namespace) -> int:
    import json

    try:
        client = BridgeClient.discover()
        if args.verbose is not None:
            verbose = client.set_runtime_log_verbose(args.verbose == "on")
            print(json.dumps({"verbose": verbose}, indent=2))
            return 0
        events = client.runtime_log(limit=args.limit)
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(events, indent=2))
    return 0


def _profile(args: argparse.Namespace) -> int:
    import json

    try:
        client = BridgeClient.discover()
        if args.action == "start":
            result = client.profile_start()
        elif args.action == "stop":
            result = client.profile_stop()
        else:
            result = {"active": client.profile_active()}
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


def _screenshot(args: argparse.Namespace) -> int:
    try:
        client = BridgeClient.discover()
        png = client.screenshot(
            key=args.key,
            label=args.label,
            rect=args.rect,
            padding=args.padding,
            window=args.window,
        )
    except (BridgeNotFoundError, OSError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1

    if args.output == "-":
        sys.stdout.buffer.write(png)
    else:
        with open(args.output, "wb") as handle:
            handle.write(png)
        print(f"[nuiitivet.dev] wrote {len(png)} bytes to {args.output}", file=sys.stderr)
    return 0


def _run_action(action: str, call) -> int:  # type: ignore[no-untyped-def]
    """Discover the bridge, invoke ``call(client)``, and print the JSON result.

    Shared by ``click`` / ``scroll`` / ``type`` / ``key``: each is a one-shot bridge client
    call whose only differences are the arguments and the result payload.
    """
    import json

    try:
        client = BridgeClient.discover()
        result = call(client)
    except (BridgeNotFoundError, OSError, ValueError, RuntimeError) as exc:
        print(f"[nuiitivet.dev] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


def _click(args: argparse.Namespace) -> int:
    if args.xy is not None:
        x, y = args.xy
        return _run_action("click", lambda c: c.click(x=x, y=y, window=args.window))
    return _run_action(
        "click", lambda c: c.click(key=args.key, label=args.label, window=args.window)
    )


def _scroll(args: argparse.Namespace) -> int:
    if args.xy is not None:
        x, y = args.xy
        return _run_action(
            "scroll",
            lambda c: c.scroll(x=x, y=y, dx=args.dx, dy=args.dy, modifiers=args.mod, window=args.window),
        )
    return _run_action(
        "scroll",
        lambda c: c.scroll(
            key=args.key,
            label=args.label,
            dx=args.dx,
            dy=args.dy,
            modifiers=args.mod,
            window=args.window,
        ),
    )


def _scroll_into_view(args: argparse.Namespace) -> int:
    return _run_action(
        "scroll-into-view",
        lambda c: c.scroll_into_view(
            key=args.key, label=args.label, align=args.align, window=args.window
        ),
    )


def _type(args: argparse.Namespace) -> int:
    return _run_action("type", lambda c: c.type_text(args.text, window=args.window))


def _key(args: argparse.Namespace) -> int:
    return _run_action("key", lambda c: c.key(args.name, modifiers=args.mod, window=args.window))


def _wait_for(args: argparse.Namespace) -> int:
    if args.key is None and args.label is None and args.text is None:
        print(
            "[nuiitivet.dev] wait-for needs one of --key / --label / --text",
            file=sys.stderr,
        )
        return 1
    return _run_action(
        "wait-for",
        lambda c: c.wait_for(
            key=args.key,
            label=args.label,
            text=args.text,
            present=not args.absent,
            timeout=args.timeout,
            window=args.window,
        ),
    )


def _snapshot(_args: argparse.Namespace) -> int:
    return _run_action("snapshot", lambda client: client.snapshot())


def _restart(args: argparse.Namespace) -> int:
    return _run_action("restart", lambda client: client.restart(fresh=args.fresh))


def _mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import run as run_mcp

    return run_mcp()


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    if args.command == "status":
        return _status(args)
    if args.command == "describe-tree":
        return _describe_tree(args)
    if args.command == "describe-state":
        return _describe_state(args)
    if args.command == "see-comments":
        return _see_comments()
    if args.command == "answer-comments":
        return _answer_comments(args)
    if args.command == "wait-comments":
        return _wait_comments(args)
    if args.command == "reload-log":
        return _reload_log(args)
    if args.command == "interaction-log":
        return _interaction_log(args)
    if args.command == "runtime-log":
        return _runtime_log(args)
    if args.command == "profile":
        return _profile(args)
    if args.command == "screenshot":
        return _screenshot(args)
    if args.command == "click":
        return _click(args)
    if args.command == "scroll":
        return _scroll(args)
    if args.command == "scroll-into-view":
        return _scroll_into_view(args)
    if args.command == "type":
        return _type(args)
    if args.command == "key":
        return _key(args)
    if args.command == "wait-for":
        return _wait_for(args)
    if args.command == "snapshot":
        return _snapshot(args)
    if args.command == "restart":
        return _restart(args)
    if args.command == "mcp":
        return _mcp(args)
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())
