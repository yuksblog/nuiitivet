"""The Mermaid diagrams under ``docs/`` avoid the mistakes that broke one before.

``mkdocs build --strict`` does not check Mermaid: a diagram that does not parse
builds clean and shows "Syntax error" on the page. This is a static check of
the mistakes this repository has made, not a Mermaid parser:

- a flowchart node id that is a Mermaid keyword (``end``, ``style``)
- a ``subgraph`` without its ``end``, or a block of a sequence diagram
  (``alt``, ``opt``, ``loop``) without its ``end``
- a ``;`` in the text of a sequence diagram's message or note
- a sequence diagram's message or note naming a participant it never
  declared, which Mermaid draws as a new participant
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Set, Tuple

import pytest

_DOCS = Path(__file__).resolve().parents[1] / "docs"
_FENCE = re.compile(r"^```mermaid\n(.*?)^```", re.S | re.M)

_RESERVED_IDS = {
    "call",
    "class",
    "classDef",
    "click",
    "default",
    "direction",
    "end",
    "flowchart",
    "graph",
    "interpolate",
    "linkStyle",
    "style",
    "subgraph",
}
_FLOWCHART_STATEMENT = re.compile(r"^(subgraph|end|style|classDef|class|click|linkStyle|direction)\b")
# Quoted text first, then the labels, removed before the node ids are read.
_QUOTED = re.compile(r'"[^"]*"')
_LABEL = re.compile(r"\|[^|]*\||\[[^\]]*\]|\([^)]*\)|\{[^}]*\}")
_EDGE = re.compile(r"\s*(?:<?-\.\s*\.->|<?-\.+->?|<?=+>|<?-{2,}>|-{3,}|<?-{2,}[xo]?)\s*")

_SEQUENCE_OPEN = re.compile(r"^(alt|opt|loop|par|critical|break|rect)\b")
_SEQUENCE_MESSAGE = re.compile(r"^([\w]+)\s*(?:-->>|->>|-->|->|--x|-x|--\)|-\))\s*[+-]?([\w]+)\s*:(.*)$")
_SEQUENCE_NOTE = re.compile(r"^Note\s+(?:over|left of|right of)\s+([\w\s,]+?)\s*:(.*)$")
_SEQUENCE_DECLARATION = re.compile(r"^(?:participant|actor)\s+([\w]+)")


def _diagrams() -> List[Tuple[str, str]]:
    found = []
    for path in sorted(_DOCS.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for match in _FENCE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            found.append((f"{path.relative_to(_DOCS)}:{line}", match.group(1)))
    return found


def _flowchart_problems(lines: List[str]) -> List[str]:
    problems = []
    depth = 0
    for line in lines:
        statement = _FLOWCHART_STATEMENT.match(line)
        if statement:
            keyword = statement.group(1)
            if keyword == "subgraph":
                depth += 1
            elif keyword == "end" and line == "end":
                depth -= 1
                if depth < 0:
                    problems.append("an 'end' closes no subgraph")
                    depth = 0
            if keyword != "end" or line == "end":
                continue
        for part in _EDGE.split(_LABEL.sub("", _QUOTED.sub("", line))):
            for node in part.split("&"):
                node = node.strip().rstrip(";")
                if node in _RESERVED_IDS:
                    problems.append(f"node id {node!r} is a Mermaid keyword: {line}")
    if depth:
        problems.append(f"{depth} subgraph(s) without 'end'")
    return problems


def _sequence_problems(lines: List[str]) -> List[str]:
    problems = []
    declared: Set[str] = set()
    named: List[Tuple[str, str]] = []
    blocks: List[str] = []
    for line in lines:
        declaration = _SEQUENCE_DECLARATION.match(line)
        if declaration:
            declared.add(declaration.group(1))
            continue
        opener = _SEQUENCE_OPEN.match(line)
        if opener:
            blocks.append(opener.group(1))
            continue
        if line == "end":
            if not blocks:
                problems.append("an 'end' closes no block")
            else:
                blocks.pop()
            continue
        if re.match(r"^else\b", line) and (not blocks or blocks[-1] not in ("alt", "critical")):
            problems.append(f"'else' outside 'alt': {line}")
            continue
        message = _SEQUENCE_MESSAGE.match(line)
        note = _SEQUENCE_NOTE.match(line)
        if message:
            named += [(message.group(1), line), (message.group(2), line)]
            text = message.group(3)
        elif note:
            named += [(who.strip(), line) for who in note.group(1).split(",")]
            text = note.group(2)
        else:
            continue
        if ";" in text:
            problems.append(f"';' in the text breaks the diagram: {line}")
    if blocks:
        problems.append(f"block(s) without 'end': {', '.join(blocks)}")
    if declared:
        for who, line in named:
            if who not in declared:
                problems.append(f"{who!r} is no declared participant: {line}")
    return problems


@pytest.mark.parametrize(("where", "source"), [pytest.param(w, s, id=w) for w, s in _diagrams()])
def test_a_diagram_avoids_the_known_mistakes(where: str, source: str) -> None:
    lines = [line.strip() for line in source.splitlines() if line.strip() and not line.strip().startswith("%%")]
    kind = lines[0].split()[0]
    if kind in ("flowchart", "graph"):
        problems = _flowchart_problems(lines[1:])
    elif kind == "sequenceDiagram":
        problems = _sequence_problems(lines[1:])
    else:
        problems = []
    assert problems == [], f"{where}: {problems}"


def test_the_check_catches_each_mistake() -> None:
    assert _flowchart_problems(["style[widgets/style.py]", "a --> style"])
    assert _flowchart_problems(["subgraph group", "a --> b"])
    assert _flowchart_problems(['a -- "x" --> end'])
    assert _flowchart_problems(['a -. "x" .-> end'])
    assert _flowchart_problems(['end["Stack[Route]"]'])
    assert _sequence_problems(["participant A", "participant B", "A->>B: one; two"])
    assert _sequence_problems(["participant A", "participant B", "alt x", "A->>B: y"])
    assert _sequence_problems(["participant A", "participant B", "A->>C: y"])
    assert _sequence_problems(["participant A", "Note over A, Z: y"])
    assert not _flowchart_problems(["subgraph group", 'a -- "end of it" --> b', "end"])
    assert not _sequence_problems(["participant A", "participant B", "alt x", "A->>B: y", "else z", "B-->>A: w", "end"])
