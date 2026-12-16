"""Fetch an m3.material.io token table and print docs/md3 table rows.

Usage:
    python3 -I m3_tokens.py fetch components/text-fields OUT_DIR
    python3 -I m3_tokens.py sets OUT_DIR/TOKEN_TABLE.<id>.json
    python3 -I m3_tokens.py table OUT_DIR/TOKEN_TABLE.<id>.json "Text field - Filled" [...]

`fetch` downloads the token JSON behind a component's Specs page and prints
the token sets the live viewer exposes. `table` prints one markdown table per
token set, resolved for the context in PREFERRED_CONTEXT.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

SITE = "https://m3.material.io"

# Context tag group display name -> preferred tag display name. A contextual
# entry carrying a tag of a listed group with another value is skipped; groups
# not listed here are neutral.
PREFERRED_CONTEXT: dict[str, str] = {
    "Audience": "3P",
    "Theme": "Light",
    "Contrast": "Default",
    "Platform": "Android",
    "Font": "Static",
    "Motion scheme": "Expressive",
    "iOS weight setting": "Default",
}

STATE_PARTS: list[tuple[tuple[str, ...], str]] = [
    (("error",), "Error"),
    (("disabled",), "Disabled"),
    (("hover", "hovered"), "Hovered"),
    (("focus", "focused"), "Focused"),
    (("pressed",), "Pressed"),
    (("dragged",), "Dragged"),
]
TOGGLE_PARTS: list[tuple[str, str]] = [("selected", "Toggle selected"), ("unselected", "Toggle unselected")]
TYPE_SUFFIXES = ("font", "weight", "tracking", "line-height", "type")
LAYOUT_SUFFIXES = ("height", "width", "size", "thickness", "offset", "min-height", "min-width")
LAYOUT_PARTS = ("padding", "gap", "spacing", "margin")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def fetch(page: str, out_dir: Path) -> None:
    """Download the TOKEN_TABLE JSON of every token viewer on `page`'s Specs tab."""
    out_dir.mkdir(parents=True, exist_ok=True)
    html = _get(f"{SITE}/{page}/specs").decode()
    main_js = re.search(r"/static/angular/main\.[0-9a-f]+\.js", html)
    if not main_js:
        sys.exit("main bundle not found in the page")
    bundle = _get(SITE + main_js.group(0)).decode()
    version = re.search(r'carbonVersion:"([^"]+)"', bundle)
    route = re.search(r'"slug":"%s","exportedCarbonFileId":"([^"]+)"' % re.escape(page), bundle)
    if not version or not route:
        sys.exit("carbonVersion or route not found in the main bundle")
    content = json.loads(_get(f"{SITE}/_dsm/content/m3/{version.group(1)}/{route.group(1)}"))
    print(f"data version: {version.group(1)}")
    for chunk in _walk(content):
        if chunk.get("libraryModuleType") != "TOKEN_TABLE":
            continue
        table_id = chunk["resourceName"].split("components/")[1]
        path = out_dir / f"TOKEN_TABLE.{table_id}.json"
        path.write_bytes(_get(f"{SITE}/_dsm/data/dsdb-m3/{version.group(1)}/TOKEN_TABLE.{table_id}.json"))
        shown = (chunk.get("moduleConfigurationOverrides") or {}).get("tokenSets")
        print(f"{path}\n  viewer shows: {shown if shown else 'all sets'}")


def _walk(node: Any) -> Any:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


class TokenTable:
    """A loaded TOKEN_TABLE JSON with context-aware value resolution."""

    def __init__(self, path: Path) -> None:
        self.system: dict[str, Any] = json.loads(path.read_text())["system"]
        group_names = {g["name"]: g["displayName"] for g in self.system["contextTagGroups"]}
        # tag resource name -> (group display name, tag display name)
        self.tags: dict[str, tuple[str, str]] = {
            t["name"]: (group_names.get(t["name"].split("/tags/")[0], ""), t["displayName"])
            for t in self.system["tags"]
        }
        self.trees: dict[str, Any] = self.system["contextualReferenceTrees"]

    def token_sets(self) -> list[dict[str, Any]]:
        return list(self.system["tokenSets"])

    def tokens(self, set_display_name: str) -> list[dict[str, Any]]:
        matches = [s for s in self.system["tokenSets"] if s["displayName"] == set_display_name]
        if not matches:
            sys.exit(f"token set not found: {set_display_name}")
        prefix = matches[0]["name"] + "/tokens/"
        found = [t for t in self.system["tokens"] if t["name"].startswith(prefix) and t.get("state") == "ACTIVE"]
        return sorted(found, key=lambda t: t["tokenName"])

    def pick(self, token: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Return the best contextual entry and whether it matched PREFERRED_CONTEXT."""
        entries = self.trees[token["name"]]["contextualReferenceTree"]
        best: dict[str, Any] | None = None
        best_score = -1
        for entry in entries:
            score = 0
            for tag in entry.get("contextTags", []):
                group, value = self.tags.get(tag, ("", ""))
                if group not in PREFERRED_CONTEXT:
                    continue
                if PREFERRED_CONTEXT[group] != value:
                    score = -1
                    break
                score += 1
            if score > best_score:
                best, best_score = entry, score
        if best is None:
            return entries[0], False
        return best, True


def source_token(tree: dict[str, Any]) -> str:
    """Nearest md.sys.* token in the reference chain, else the nearest reference."""
    chain: list[str] = []
    node = tree
    while node.get("childNodes"):
        node = node["childNodes"][0]
        chain.append(node.get("tokenName", ""))
    for name in chain:
        if name.startswith("md.sys."):
            return name
    return chain[0] if chain else ""


def _num(value: float | None) -> str:
    return "%g" % value if value is not None else "0"


def format_value(resolved: dict[str, Any]) -> str:
    """Format a resolvedValue the way docs/md3 tables write it."""
    if "color" in resolved:
        c = resolved["color"]
        return "#%02X%02X%02X" % tuple(round(c.get(k, 0) * 255) for k in ("red", "green", "blue"))
    if "opacity" in resolved:
        return _num(resolved["opacity"])
    for key in ("length", "elevation"):
        if key in resolved:
            return _num(resolved[key].get("value", 0)) + "dp"
    if "shape" in resolved:
        shape = resolved["shape"]
        if shape.get("family") == "SHAPE_FAMILY_CIRCULAR":
            return "full"
        default = shape.get("defaultSize", {}).get("value", 0)
        corners = [shape.get(k, {}).get("value") for k in ("topLeft", "topRight", "bottomRight", "bottomLeft")]
        if any(c is not None for c in corners):
            tl, tr, br, bl = (_num(c if c is not None else default) for c in corners)
            if tl == tr and br == bl:
                return f"{tl}dp top / {br}dp bottom"
            return f"{tl}dp / {tr}dp / {br}dp / {bl}dp"
        return _num(default) + "dp"
    if "fontWeight" in resolved:
        return _num(resolved["fontWeight"])
    for key in ("fontSize", "lineHeight", "fontTracking"):
        if key in resolved:
            return _num(resolved[key].get("value")) + "pt"
    if "fontNames" in resolved:
        return resolved["fontNames"]["values"][0]
    if "type" in resolved:
        t = resolved["type"]
        return "%s / %s / %spt / %spt / %spt" % (
            t["fontNames"]["values"][0],
            _num(t.get("fontWeight")),
            _num(t.get("fontSize", {}).get("value")),
            _num(t.get("fontTracking", {}).get("value")),
            _num(t.get("lineHeight", {}).get("value")),
        )
    return ""


def group_of(suffix: str) -> str:
    """Derive the Group column from a token name suffix."""
    parts = suffix.split(".")
    states = [label for keys, label in STATE_PARTS if any(k in parts for k in keys)]
    toggles = [label for key, label in TOGGLE_PARTS if key in parts]
    if toggles:
        return " / ".join((states or ["Enabled"]) + toggles)
    if states:
        return " / ".join(states)
    if parts[-1] in TYPE_SUFFIXES or (parts[-1] == "size" and any(p.endswith("text") for p in parts)):
        return "Typography"
    if parts[-1] == "shape":
        return "Shape"
    if "motion" in parts:
        return "Motion"
    if parts[-1] in LAYOUT_SUFFIXES or any(p in parts for p in LAYOUT_PARTS):
        return "Layout"
    return "Enabled"


def table(path: Path, set_names: list[str]) -> None:
    """Print one markdown table per token set."""
    data = TokenTable(path)
    for set_name in set_names:
        print(f"### {set_name}\n")
        print("| Token Set | Group | Label | Token | Source token | Value | Notes |")
        print("|---|---|---|---|---|---|---|")
        for token in data.tokens(set_name):
            entry, matched = data.pick(token)
            resolved = entry.get("resolvedValue", {})
            value = format_value(resolved)
            notes: list[str] = []
            if "shape" in resolved:
                notes.append("Resolved as rounded corners.")
            if not matched:
                notes.append("No entry matches the preferred context; first entry used.")
            if not value:
                notes.append("No resolved value in the token table.")
            suffix = token.get("tokenNameSuffix") or token["tokenName"]
            cells = [
                set_name,
                group_of(suffix),
                token["displayName"],
                token["tokenName"],
                source_token(entry.get("referenceTree", {})),
                value,
                " ".join(notes),
            ]
            print("| " + " | ".join(cells) + " |")
        print()


def sets(path: Path) -> None:
    """List the token sets in a token table with their active token counts."""
    data = TokenTable(path)
    for token_set in data.token_sets():
        count = len(data.tokens(token_set["displayName"]))
        print(f"{token_set['displayName']}\t{count}\t{token_set['state']}\t{token_set['tokenSetName']}")


def main(argv: list[str]) -> None:
    if len(argv) >= 3 and argv[0] == "fetch":
        fetch(argv[1], Path(argv[2]))
    elif len(argv) == 2 and argv[0] == "sets":
        sets(Path(argv[1]))
    elif len(argv) >= 3 and argv[0] == "table":
        table(Path(argv[1]), argv[2:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
