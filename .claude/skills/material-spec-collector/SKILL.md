---
name: material-spec-collector
description: Collect Material Design 3 component specs and design tokens from m3.material.io into docs/md3/ in the buttons.md table format.
---

# Material Spec Collector

Collect a Material Design 3 component's specs and design tokens from
`m3.material.io` into `docs/md3/`.

## Output Contract

- Read `docs/md3/buttons.md` first; the new page mirrors its structure.
- Write to `docs/md3/<component_name>.md` (snake_case).
- Sections: title, source URL, collected date, summary bullets,
  `## Tokens & Specs`, `### Token Sets Discovered`, one table per token set
  with the columns `Token Set | Group | Label | Token | Source token | Value | Notes`.

## Workflow

`scripts/m3_tokens.py` does the fetching and resolving; run it with
`python3 -I` and give it a new, empty scratch directory for the downloads.

### 1. Fetch the token JSON

```sh
python3 -I scripts/m3_tokens.py fetch components/<page> <scratch_dir>
```

It reads the page's content JSON, downloads the `TOKEN_TABLE.<id>.json` behind
each token viewer on the Specs tab, and prints the data version and the token
sets each viewer shows. The JSON is the source of truth; when the script
breaks on a site change, the same files are in the browser's network
resources under `_dsm/content/m3/` and `_dsm/data/dsdb-m3/`.

### 2. Choose the token sets

```sh
python3 -I scripts/m3_tokens.py sets <scratch_dir>/TOKEN_TABLE.<id>.json
```

- Tabulate the sets the viewer shows.
- `Tokens & specs` and `Baseline tokens & specs` are separate sets.
- Deprecated and baseline sets stay out unless the user asks.
- With several viewers, take the first (current) one.
- An `ACTIVE` set that the JSON holds but the viewer hides goes in a summary
  bullet; tabulate it when the user asks or the page already carries it.

### 3. Print the tables

```sh
python3 -I scripts/m3_tokens.py table <json> "<token set>" ["<token set>" ...]
```

Paste the output under `## Tokens & Specs`. Rows are sorted by token name;
`Label` is the token's display name as published.

### 4. Re-collecting a page

Diff the new rows against the page's. Keep the page's own sections (design
notes, summary) and rewrite the summary bullets that changed. Tell a spec
change apart from a context change: a value that moved only because a
different contextual entry was picked is not a spec change.

## Context Selection

Most tokens carry several contextual entries, each tagged with context tags
from tag groups. The script picks the entry that fits this context:

| Tag group | Preferred tag |
| --- | --- |
| Audience | 3P |
| Theme | Light |
| Contrast | Default |
| Platform | Android |
| Font | Static |
| Motion scheme | Expressive |
| iOS weight setting | Default |

An entry with a tag of a listed group but another value (Dark, 1P Baseline,
iOS, Variable, …) is skipped; among the rest the one matching the most
preferred tags wins. Groups not listed are neutral.

- Match tags by group and display name, never by a hard-coded tag ID.
- Typography tokens carry no Theme tag; this context resolves them to Roboto
  (Static font, 3P).
- "Expressive" is only a Motion scheme tag. Expressive component values come as
  their own token sets, not as a context of an older set.

## Value Formatting

- Colors: `#RRGGBB`; a shadow that is black with `alpha: 1`: `#000000`
- Opacity: decimal string (`0.08`)
- Length, elevation: `dp`
- Shape: corner size, `20dp`; per-corner shapes `4dp top / 0dp bottom`; circular `full`
- Typography: font, weight, `pt` sizes; a type style is
  `Font / weight / size / tracking / line height`

## Groups

From the token name suffix, in this order:

- State parts: `Error`, `Disabled`, `Hovered`, `Focused`, `Pressed`,
  `Dragged`, joined with ` / ` (`Error / Focused`)
- Toggle parts: `Toggle selected`, `Toggle unselected`, after the state or
  `Enabled` (`Enabled / Toggle selected`)
- `Typography`: font, weight, tracking, line height, type, text size
- `Shape`, `Motion`, `Layout` (sizes, heights, widths, padding, gaps)
- `Enabled` otherwise

## Validation

- Spot-check representative values against the live viewer.
- No table is empty, and no row notes "first entry used" or "no resolved
  value" without a summary bullet explaining it.
- One container color per color variant, one size token per size set.
