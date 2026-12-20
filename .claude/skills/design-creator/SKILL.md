---
name: design-creator
description: Create or update a design document in docs/design/: what a design doc carries and what the code keeps, when a doc changes, the boxes a page draws and their homes, the page with its map and zooms, the sections (Structure, Platforms, Sequence, Rules), the text and its source, the review by a fresh reader, the checklist.
---

# Design Creator

Creating and updating design documents in `docs/design/`. The pages are
built into the site and reached by link, not from the sidebar.

**The reader builds or changes the framework; they do not use it.**

## What a Design Doc Carries

**A design doc carries what no one file shows.** Every other fact has a
place of its own, and the design doc does not repeat it:

| Fact | Place |
| --- | --- |
| What a caller of one API can observe | That API's docstring |
| How a user does something, and what surprises them | The guide |
| A contract every Widget or Modifier of its kind keeps | `widget-creator` or `modifier-creator` |
| What a reader of one file can see | The code |
| What no one file shows: the roles, the relations between them, and the rules an editor breaks without passing any API | The design doc |

**What one file shows is the code's.** The map draws none of these, and no
line, edge or message names them:

- a relation inside one role, such as one Material widget showing another
  as its child
- a hook a role's base calls and some of its members override
- a call to a helper that keeps no state and carries no rule, such as a
  parse or a clamp, and a call to log or report a failure, such as
  `common/logging_once.py`, which nearly every module makes
- a class's own parts, its attributes, its methods and its bases
- an order inside one module
- a function, an argument or a private member

A zoom draws a relation inside one role only where a rule binds it. A rule
or a row may name a class, a function or a private member.

**The diagrams are drawn for a person.** A person cannot piece together a
structure spread over many files; an agent reads the files. A diagram is
small enough to take in at a glance. The Rules are read by both.

## When a Doc Changes

**A doc changes only when a role, a relation between roles or a rule
appears or disappears.** A new argument, method or feature leaves the page
as it was. A new file of an existing role is added to its row, unless the
row says "such as", and to `homes.md`. A feature PR that finds none of these
leaves the design doc alone.

**A page rewritten to this skill is read against the code, not only against
its old text.** The rules the code keeps and the old page never stated are
found there. Each old rule is put to the three questions afresh; having
been a rule is no reason to stay one. The rows of the boxes it draws are
checked against the code; a row that does not fit is reported, not
followed.

**A rule, an edge or a contract states what the design intends.** A rule
some code path keeps stays, and each path that breaks it is reported as a
bug. A sentence no code path keeps is no intent: it is dropped. A contract
written into `widget-creator` or `modifier-creator` is held to the same
test.

## Boxes

This section defines the words the rest of the skill uses.

- A **module** is one `.py` file, or a static file of the page (`.mjs`,
  `.html`), as `homes.md` lists them.
- A **role** is the modules one sentence says the purpose of (A Role).
- A **relation** is one module calling another, or registering a callback
  with it. An import with no such call, or for types only, is no relation. A
  holding is a relation only where a rule is about it.
- A **box** is a node of a `flowchart`. On the map a box is a role or an
  actor outside the code. In a zoom a box is a module, a class, or the rest
  of the enlarged role. On the level-2 page a box is a process or a system
  outside it.
- A **subject** is one `##`: the overview, which comes first, or a zoom.
- The **boundary** is the one `subgraph` of a diagram: the subject's own
  boxes stand inside it, every other box outside.
- A **line** joins two boxes of the map, or a box outside the boundary and
  the boundary, and carries no label. An **edge** joins two boxes of a
  zoom, or a box outside the boundary and the boundary, and says what
  passes.

### A Role

**A role is the modules one sentence says the purpose of.** The sentence
says what the other boxes reach the role for, and it is the Role cell of
the role's row. A module the sentence is true of belongs to the role. A
role whose purpose takes two sentences, or two purposes joined by "and", is
two roles. A role starts from a package: a package the page homes is
divided into one role per purpose, and modules of different packages with
one purpose are one role. `Row`, `Column` and `Grid` are one role, the
containers. A new member then changes no diagram.

**A role's lines are the relations of all its members.** A member's relation
to another box is a line of its role, whether or not the other members
have it. A role is never divided by the lines its members have. How a member
keeps the role's contract is not drawn. The Material widgets are one role,
though only some of them open the overlay; the role has a line to the
overlay. A member a rule binds alone is a box of its own only in its role's
zoom, where its rule makes one (The Overview and the Zooms).

**A role's members on different platforms are one role.** The in-app bar of
Windows and Linux and the global bar of macOS are one role, the surface. The
Platforms table says which module fills it where.

**A box is the page's own or an endpoint.** The page's own boxes are the
ones homed on it. Every other box is an endpoint: a role homed on another
page, or an actor outside the code (the app's code, the human, a thread).
An endpoint is drawn as the role it plays for this page's roles:
`runtime/window.py`, `backends/pyglet/runner.py` and pyglet are "the window"
to a page about drawing a frame. Where another page draws the role as one
package, the endpoint is that package (`observable/`).

**A role played by modules homed here and modules homed elsewhere is two
boxes:** the page's own modules and an endpoint, with the same lines.

### Homes

**A module has one home.** One page draws it in a box of its own. Every
other page draws it only inside an endpoint.
`homes.md` beside this file names each module's home, and
`tests/test_design_doc_homes.py` checks the table against the pages and the
source tree. A change that moves a home, or gives a module one, edits that
table too. A module the page no longer draws in a box of its own is given
another home or `-`. A module an endpoint names with no row in `homes.md` is
reported, and gains one.

**A package with nothing to write is no role of any page.** A package whose
relations are all inside itself, and which no rule binds inside, such as
the Skia wrapper in `rendering/skia/`, has the home `-`. A rule of another
page may still name it, as an endpoint of that page's boxes. Other pages
draw it only inside an endpoint.

### Hooks

**A hook is a method one role calls and another role overrides, or a
callback one role registers with another.** A hook between two roles is a
line. An overridden method's line runs from the caller to the role
that overrides it: the window asks for its default overlay, and a design
system answers. A registered callback's line runs from the role that
registers it, as under The Map. A hook called and filled inside one role is
the code's. A method `Widget` declares for every widget to answer, such as
its layout, its paint or its hit test, is the widgets' contract in
`widget-creator`, never a line. A method of `Widget`'s own parts that other
code calls, such as `mark_needs_layout`, is a call like any other.
`ModifierElement.apply`, which every modifier answers, is the modifiers'
contract in `modifier-creator`, never a line.

**An endpoint reached only through a hook is named by the hook.** The
subject's code does not import the package that fills it, and another
package may fill the same hook. The box is "the design system's overlay",
never "Material". Its row names no module of that package, and links the
page that homes the module filling the hook.

## The Page

**A page is a module page, a concept page or the level-2 page.** A module
page draws the roles homed on it. A concept page states a promise that roles
homed on many pages keep: work on the widget tree runs on the UI thread; a
handler's failure never stops the app. `homes.md` lists the concept pages.
A package the app imports, such as `remote/`, has a module page, even where
it serves a concept's promise. Every page carries the same sections, in the
same order.

**The outline comes first, and the headings are the outline.** Before any
prose, write the page's tree in the reply: the overview with its boxes,
then each zoom with the box it enlarges and the rules that make it, each
subject's sections and its boxes. A subject is a `##`. A section is a
`###`, Purpose excepted. A Sequence case is a `####`, and no other `####`
is used. The sections divide their subject with no gap and no overlap; the
zooms enlarge only the boxes a rule needs.

**The `#` title carries no paragraph on any page.** The first subject's
Purpose is the page's.

### The Overview and the Zooms

**The first subject is the whole page: its map, its table and the rules
between its boxes.** A page with no zoom has one `##`, named as the title.
A page with zooms opens with `## Overview`.

**A zoom is the `##` of one box of the map, made only where a rule binds a
relation inside that box.** A box has at most one zoom, named as the box.
The first sentence of its Purpose names the box. The zooms follow the
overview in the order of the map table's rows.

- The zoom draws the box's modules the rules name, each a box, and the rest
  of the role as one box whose row says "such as". Where a rule binds two
  or more classes of one module, those classes are boxes in place of their
  module, though another rule names the module.
- The enlarged box is the boundary. A box a relation of the rules reaches
  outside it is drawn as on the map, outside the boundary, and its edge
  runs to the boundary.
- It draws the relations of all its rules and no other. A rule that names
  the only modules allowed a relation draws their edges. A rule that
  forbids a relation draws none.
- A box with no edge is not drawn, though a rule names it: its row in the
  table goes too. The rest of the role is drawn only where it has an edge.
- A platform's implementation is drawn in the zoom of the box it fills,
  only where a rule binds it.

**A rule is written in one subject.** A rule that binds relations between
boxes of the map is written in the overview. A rule that binds a relation
inside one box is written in that box's zoom. A rule on how one module
imports another binds the relation between them, though an import alone is
none. A rule that would bind inside two boxes is two rules. A rule on who
writes or reads a module's member binds the writers' or the readers'
relations to that module, though a read alone is none. A rule about one
module that binds no relation to another module of its box stays in the
overview. An endpoint is never zoomed: a rule that binds inside a role
homed elsewhere is written on its home page.

### A Concept Page

**A concept page's map draws the roles that keep its promise.** Its Purpose
states the promise. Its own boxes, where it has any, are shared parts, one
for each purpose: each the one place the code keeping the promise asks or
calls for that purpose, such as `runtime/threading.py`, which says whether
code runs on the UI thread. Every other box is an endpoint. Its Rules bind
the roles of many pages so the promise holds; each lives on the concept
page, not on the pages of those roles. Its only zooms are of its shared
parts. On a concept page with no own
box, every line rests on a rule of the page, and the map has no boundary.

### The Level-2 Page

**`SYSTEM.md` draws the whole framework at C4 level 2.** Its own boxes are
the framework's processes: the app's process, a worker, the MCP server, the
web tools. Its endpoints are the systems outside them: the browser, the OS,
the coding agent. Its boundary is the framework. A line between an endpoint
and a process runs to the process: which process talks to the browser, the
OS or the agent is what the page is for. It has one `##`, its map and a Box
then Role table. Its Rules bind relations between processes only. It draws
no module, and `homes.md` does not list it. Every other page is drawn at C4
level 3. No diagram mixes the two levels; an actor outside the code may
stand on a level-3 diagram.

## The Sections

Each subject carries these sections, in this order. Each but Purpose is a
`###` under its `##`.

| Section | Carries |
| --- | --- |
| Purpose | What the subject is for, in a sentence or two, directly under the subject's heading with no heading of its own. It explains no mechanism and defines no term |
| Structure | The subject's one `flowchart`, then a table with a row per box and its role |
| Platforms | Which module fills a role on each platform. Present only where a role has an implementation per platform |
| Sequence | The orders across participants that a rule rests on, one `sequenceDiagram` per case. Present only where a rule rests on such an order |
| Rules | What a person editing these modules must keep, where no docstring of an API they call, override or implement tells them. Present only where the subject has such a constraint |

### Structure

**Each subject has one `flowchart`, then its table.** One sentence before
the diagram says what it shows ("the roles of a frame and who reaches
whom"). The sentence defines no term and retells no line.

**A diagram holds at most nine boxes, endpoints included and the boundary
not.** A map past nine
first merges the endpoints that play one role for the page, then the own
roles under a wider purpose. Where the page's own roles still pass nine, the
page is two pages. A zoom past nine says its box is more than one role:
split the box on the map.

#### The Map

**The overview's diagram is the map: every box of the page, and who reaches
whom.**

- The map draws every role the page's own boxes reach or are reached by,
  and every such line.
- The boundary is the page's subject, named as its Purpose names it
  ("Material", "a widget"). The page's own boxes stand inside it, the
  endpoints outside. No own box bears the boundary's name.
- A line between an endpoint and an own box runs to the boundary, never
  into it. Which own box the endpoint reaches is said by the rules, where
  one binds it. `SYSTEM.md` alone draws such a line to the own box (The
  Level-2 Page).
- A line carries no label. An arrow runs from the side that starts the
  exchange to the side that answers, as a call runs. A callback or a
  subscription rides the line of its registration, from the side that
  registers.
- Two relations running the same way between two boxes are one line. Two
  boxes that reach each other are one line with an arrow at each end.
- A relation inside a role is not drawn.
- A line between two endpoints is drawn only where a rule of the page rests
  on it.
- No line runs from a box to itself.
- No `subgraph` but the boundary. The wish to group boxes inside it says
  they are one role.

What passes along a line is said by the rows of its two boxes, and by the
rule that binds it.

#### A Zoom's Diagram

**A zoom's diagram draws only the relations its rules bind.**

- An edge says what passes between two boxes, in a few words: "registers
  the menu", never `register_slot(slot)`. It names what the relation is
  for, not the events or calls that make it up.
- Two relations with different purposes are two edges: "clears the focus a
  press left" and "asks for a frame". Steps of one relation running the
  same way between two boxes are one edge; their order is a Sequence case
  where a rule rests on it.
- No edge names a function, an argument or a private member. A class box
  lists no attribute and no method.
- No edge runs from a box to itself, and no `subgraph` but the boundary.
- Inheritance is no edge, and no `classDiagram` draws it. A holding is an
  edge only where a rule of the zoom is about it ("holds weakly").

#### The Participants Table

**A Box then Role table closes the Structure, a row per box of the
diagram,** in the order the reader meets the boxes: the page's own first,
then the endpoints. It is the index a reader returns to once the diagram
has named the boxes. The Role cell is one sentence that stays true while
features come and go: "the one path an entry is activated through", not the
list of what the module does today. A class's defining hook may be named in
it ("a widget with a `build()`").

- A box of several modules has one row. Its Role cell is the purpose, a
  colon, the modules. Where a new feature adds a module to the box, as a new
  widget joins the widgets that name a colour by its role, the cell names
  two or three with "such as", and its purpose says what makes a module one
  of them. Otherwise it names every module.
- An endpoint's row says what it is, and links each page its modules have
  their home on. A module with no home gets no link. An endpoint drawn as
  another page's package names the modules a line lands on. An endpoint any
  new module may join, such as every `Widget` subclass, names two or three
  with "such as" and links their pages.
- A box the overview already has a row for keeps its Role cell in a zoom,
  and ends it with "(Overview)" in place of the links.
- The boundary has no row: the subject's Purpose says what it is.

### Platforms

**Platforms says which module fills a role where.** A table, a row per role
that varies, a column per platform, the browser included; each cell names
the module that fills the role there, with a link where its
home is another page. A platform where nothing of the subject fills the role
says "none", and names what does the work there, if anything. A rule about
how the implementations share the platforms follows the table. The section
covers the subject's own boxes only: an endpoint whose modules differ per
platform names them in its row.

### Sequence

**A Sequence case draws an order across participants that a rule rests
on.** When a rule holds only because one step comes before another, across
participants, that order is a case under a `####` named for it, and the
rule keeps only what holds: "A Tab press reaches the innermost `FocusScope`
before the Tab stops are collected", with the window, the scope and the
traversal drawn above it. An order no rule rests on is no case. A case is
never drawn first and a rule then written to hold it.

**An order the code shows in one place is no case.** An order inside one
module, between its classes included, is the module's code. So is an order
one function's body calls in turn, even when its stages sit in other
modules. A chain, each function calling the next, and overrides joined by
`super()` have no such body; their order is a case where a rule rests on
it.

**A participant is a box of the subject's diagram, or an actor drawn on
it.** A case under the overview has the map's boxes as participants; a case
under a zoom has the zoom's boxes. A box that acts on another instance of
itself, as a parent's lifecycle mounts its child or the bridge starts its
successor, is a second participant for that instance, named with it in
parentheses: `the widgets (child)`, `dev/bridge.py (new process)`. A box
called on several widgets by others stays one participant; the messages say
which.

**A message goes from one participant to another, in words, like an edge.**
It names the stage, not the function. A self-message (`W->>W`) and a `Note`
are what one module decides inside itself, and are not drawn. An `alt`
draws the branch the rule names; an `opt` a stage that runs only sometimes,
a `par` the stages that run at once, and a `loop` a stage that repeats,
where the rule rests on them.

### Rules

**Rules hide in who alone writes a thing, which way the imports go, which
thread or phase runs a thing, which reference keeps a thing alive, and where
a failure stops.** Each is broken without passing an API. These say where to
look. A sentence is a rule by the question below, never by its shape: a fact
reworded to look like a rule is still the fact.

**One question decides where a constraint is written.** Name the person who
would break it, then ask in this order; the first yes is its place.

1. Is it a contract every Widget or Modifier of its kind keeps? The contract
   in `widget-creator` or `modifier-creator`, one bullet each, beside the
   bullets of its kind. Every contract a widget keeps goes there, not only the
   ones broken before
2. Do they call, override or implement an API, by name or by shape, whose
   docstring says it or can say it? That API's docstring, as its contract. A
   module's docstring is no such API. The caller may add a one-line comment
   that it relies on it
3. Otherwise they break it without passing any API: a rule of the design doc

**Two kinds are a rule even when they land in 1 or 2.** A constraint two
people break in different ways, one of them passing no API, is written in
both places: no docstring is in front of that one, and a skill stands alone.
A constraint inside one package that no API of another package states, such
as its import direction, is a rule, whoever breaks it. Any other rule is not
repeated in an API's docstring, and no other contract is repeated in the
design doc. Only what lands in 3, and these two kinds, is called a rule. The
statement that keeps a rule may carry a one-line comment saying why it is kept
there (`# a top-level import cycles through material`).

- "`_parent` is written by `ChildrenStore` and the builder only": an
  overlay that sets `child._parent` calls no API of the store. A rule
- "`menus/` imports neither `menubar/` nor `material/`": an import passes no
  API. A rule
- "The overlay reports a popup's entry as settled only after it is
  dismissed": the bar meets it in the docstring of the overlay call it
  makes. That call's contract
- "An entry's callback runs after its check is written": only the
  controller's activation keeps this order, and its editor has it in front
  of them. The activation's docstring

**A contract for another extension point is a rule when no API leads to
it.** A new surface of the menu bar, a new traversal policy or a new backend
is written by someone who has not yet chosen what to call. "Every activation
goes through the controller" is a rule; "the caller checks that the entry is
enabled" is the docstring of the activation it calls.

**A sentence that is not a rule goes to its place** in the table under What
a Design Doc Carries. A docstring that is to carry a sentence taken off the
page is read; a stale one is fixed in the same change. The reason a rule was
chosen over an alternative goes to the issue that decided it, none of the
places. One fact can yield two sentences, the rule for the design doc and
the surprise for the guide. Each sentence of the draft is held against the
docstrings of the modules it names and the guide pages of its subject, open
beside it; a sentence either already says is deleted. A rule stays though a
module's docstring says it, since a module's docstring is no API (question
2).

A behaviour the reader would predict from the OS or the browser they already
use is written nowhere: not in the guide, which carries only what surprises,
and not in the design doc unless a relation between roles rests on it. Tab
skipping a hidden panel, a modal that traps Tab and hands focus back, are
such behaviours.

**A rule lives on the page whose own boxes it binds.** A rule that binds a
relation between a page's own box and an endpoint lives on that page, such
as the focus the window holds, on the page of the focus nodes. A rule that
keeps a concept page's promise lives on the concept page. Every other page
leaves it out; a row or a sentence that needs it links that page. Which
subject of the page holds it is said under The Overview and the Zooms.

**A rule names the boxes of its subject or the code's own names**, private
ones included (`_parent`).

A rule on a private member that only its owner class writes is not written;
the leading `_` says it. A rule on who writes a member is kept only where
code outside its owner writes it.

**A rule is a constraint, not a decision.** "The tree is never mutated." is
complete. "The tree is never mutated, since a mutated tree would drift from
the code" carries the reason into the doc. An outcome the design guarantees
is not a reason: "a subtree its parent dropped is freed by reference
counting" is a rule, beside the rule on the weak links that keep it. Where
no outcome can be named, the order is the rule: "a frame reveals the focused
widget after its layout and before its paint".

## The Text

### Sentences

**Short sentences, dense from the first line to the last.** Each sentence
carries a fact the reader does not have. A fact is stated once; it is
repeated only where the two places are far apart.

**Open with the thing and its verb, not an abstraction of it.** "Site
capture is a construction-time concern" makes the reader translate back to
"the runner wraps `Widget.__init__` and records the frames"; write the
second.

**A sentence carries one fact, whole.** Two facts that would each stand
alone, joined by "and" or a colon, are two facts in a sentence that got
shorter and harder. Give each its own sentence, or delete the one the reader
does not need. An action joined to its result is one fact. So is a statement
with its examples or its members after a colon, as a row's role and the
modules of its box.

**One thing keeps one word, and a pair one order.** A box takes the word the
code's docstrings or another page already use for it. A word coined for a
role keeps that meaning on every page. Two terms named together (a file or a
folder) appear in the same order in every sentence, the title's order when a
title names them.

**A design doc does not point at the guide and does not cite an issue
number.** Write what the pointer would have said. Links between design docs
are fine. Enforced by `tests/test_design_docs_stand_alone.py`.

### Source

**Wrap by the rendered width that `scripts/docs/check_wrap.py` checks.** A
link counts as its text; the URL adds nothing. Counting the URL breaks a
short sentence in two around its link.

**Every diagram is a `mermaid` fence.** It renders on the site and on
GitHub, diffs as text, and a tool that never renders it can still read it.

- `flowchart` for the map and a zoom. A box's label breaks after its folder
  (`widget["widgeting/<br>widget.py"]`). A role of several modules carries
  its name alone. The page's own boxes keep the theme's fill; every
  endpoint, an actor included, takes `classDef endpoint fill:none`. A white
  fill hides the label in the dark theme. No hex colour:
  `tests/test_design_docs_stand_alone.py` reads `#999` as an issue number.
  The boundary is `subgraph id[name]` closed by `end`, after the boxes
  outside it; a line to the boundary names its id (`code --> W`), and a
  line both ways is `<-->`
- `sequenceDiagram` for a Sequence case: a participant's label breaks after
  its folder too (`participant L as widgeting/<br>widget_lifecycle.py`)
- a `text` fence for a small spatial nesting (boxes inside boxes) when the
  drawing *is* the point

`mkdocs build --strict` does not validate Mermaid syntax.
`tests/test_docs_mermaid_diagrams.py` checks every diagram under `docs/` for
the mistakes made before: a node id that is a Mermaid keyword (`style`,
`end`), a block without its `end`, a `;` in a sequence diagram's text, a
participant never declared. Name the node after the module (`mbstyle`,
`safecall`, `lerp`).

## Review by a Fresh Reader

The author's own reread misses what the author folded in: a rule its API's
docstring should carry, a box with no row, a word that names a frame in one
sentence and a line in the next. Before the draft reaches the user, hand it
to a subagent that has no other context.

Name the files it may read: this skill file, `homes.md`, the page, the guide
pages of the same subject, and the modules the page names. It reads the
modules to check each rule, each row and each relation against the code.

The agent reviews the whole page, not the lines the edit touched. An edit
breaks a level it did not rewrite: a new section joins a set on another
axis, a new sentence gives a step a second action. Do not tell the agent
which lines changed.

Run the agent on Opus: pass `model: "opus"`. An agent given no model runs on
the session's model, whichever that is.

Tell it to hold every item of the checklist below against the page, to put
the three questions to every rule, and to report each miss by heading and
sentence. It skips the items that need a tool; those stay with the author.

Fix what it finds inside the edit the user agreed to. A finding outside it
is reported to the user, not applied: the PR that adds a box does not
restyle the page around it. A finding that changes the page's shape (a
heading renamed, a zoom added or dropped, a box split or merged) changes the
outline the user saw, on a page rewritten whole too: it is reported as a
proposal, with the sentence that would change. A finding on a passage the
user wrote changes the flagged words only.

A page the agent passes is not finished; a page it has not read is not
reviewed.

## Checklist

One item per section, in the body's order.

- [ ] **What a design doc carries:** the map draws nothing one file shows; no line, edge or message names a function, an argument or a private member: `grep -nE -- '-- "[^"]*(\(|[a-z]_[a-z]|\b_[a-z])|-->\|[^|]*(\(|[a-z]_[a-z]|\b_[a-z])[^|]*\|' docs/design/<page>.md` prints nothing, and every message line of each `sequenceDiagram` is read
- [ ] **When a doc changes:** the change adds or removes a role, a relation between roles or a rule, or adds a module to a role's row and to `homes.md`, or rewrites the page to this skill; a row that says "such as" gains no module; a rewritten page was read against the code, each old rule put to the three questions afresh, each row checked and a misfit reported; each rule, edge and contract states what the design intends, kept by some code path, each path that breaks it reported as a bug
- [ ] **Boxes:** each map box is a role whose purpose is one sentence, true of every module it names, or an actor; no role is divided by the lines its members have, and its lines are all its members' relations; members on different platforms are one role; each endpoint is the role it plays for the page, drawn as the package where another page draws it so; a role homed here and elsewhere is two boxes; a package with nothing to write has the home `-`, and a module an endpoint names with no row in `homes.md` is reported; a hook is a line only between two roles, a method `Widget` declares for every widget none; an endpoint reached only through a hook is named by the hook, its row naming no module of the filler; homes are in `homes.md`: `uv run pytest tests/test_design_doc_homes.py`
- [ ] **The page:** the outline was written in the reply before the edit; every heading in the diff is one of its nodes; `##` subjects, `###` sections but Purpose, `####` only for Sequence cases: `grep -n '^##' docs/design/<page>.md`; the `#` title has no paragraph; the overview comes first, `## Overview` on a page with zooms and named as the title otherwise; each zoom enlarges one box, is named as it, its Purpose naming the box first, is made only for a rule that binds a relation inside that box, follows the map table's order, and draws the modules its rules name, classes in place of their module where a rule binds two or more, the rest of the role as one box, and no box with no edge; each rule is written in one subject: between boxes in the overview, inside one box in its zoom; no endpoint is zoomed; a concept page is listed in `homes.md`, its Purpose the promise, its own boxes shared parts, one for each purpose, where it has any, its only zooms of those parts; `SYSTEM.md` draws processes and no module
- [ ] **The sections:** each subject's sections are in the table's order and present only where the table says; each Purpose is a sentence or two that explains no mechanism and defines no term
- [ ] **Structure:** each subject has one `flowchart` with one sentence before it, then a Box then Role table, own boxes first; at most nine boxes in each diagram, the boundary not counted; the map draws every role the page's own boxes reach or are reached by, the own boxes inside one boundary named as the subject and the endpoints outside it, every line between an endpoint and an own box ending at the boundary, on `SYSTEM.md` at the process, every line with no label, each arrow from the side that starts the exchange, a callback or a subscription on the line of its registration, two relations the same way as one line, two boxes that reach each other as one `<-->` line, no relation inside a role, no line between two endpoints that no rule rests on; a zoom draws only its rules' relations, the enlarged box as its boundary and each edge to a box outside it ending at the boundary, each edge one relation in a few words, a forbidden relation not at all, a holding only where a rule is about it, a class box with no attribute and no method; no line or edge from a box to itself; one `subgraph` in each diagram, the boundary, which has no row, and no `classDiagram`: `grep -c 'subgraph' docs/design/<page>.md` is at most the number of `flowchart`s and `grep -n 'classDiagram' docs/design/<page>.md` prints nothing; every box has a row, its Role cell one sentence, a group row naming every module or "such as" two or three, an endpoint row linking its home pages, a row the overview has ending with "(Overview)" in a zoom
- [ ] **Platforms:** a role with an implementation per platform has a row, a column per platform, the browser included, "none" where nothing of the subject fills it
- [ ] **Sequence:** every case is an order across participants a rule rests on, under its own `####`, which no one module and no one function's body shows; every participant is a box of the subject's diagram or an actor on it, another instance of a box a second participant named in parentheses; each message names a stage in words; no self-message and no `Note`: `grep -nP '^\s*(\w+)-+>>[+-]?\1\s*:|^\s*Note ' docs/design/<page>.md` prints nothing
- [ ] **Rules:** each rule was put to the three questions in order and landed in 3, or is broken by two people one of whom passes no API, or is a constraint inside one package that no API of another package states; an extension point no API leads to has its contract as a rule; each sentence that landed in 1 or 2 is moved there, and no fact was reworded to look like a rule; each docstring that took a sentence was read and, if stale, fixed; each sentence held against the docstrings and the guide, open beside the draft, and what either already says deleted; no behaviour the OS or the browser predicts; each rule lives on the page whose own boxes it binds, or on the concept page whose promise it keeps, and names its subject's boxes or the code's names; a Widget or Modifier contract is in its skill; no reason, no alternative, no history: `grep -nwE 'because|since|so that' docs/design/<page>.md`, every hit read, every reason deleted
- [ ] **The text:** one fact per sentence, each opening with the thing and its verb; one word for one thing, and each pair of terms in one order on the whole page: grep for each pair; no link into `docs/guide/` and no issue number: `uv run pytest tests/test_design_docs_stand_alone.py`; lines wrap by the rendered width: `uv run python scripts/docs/check_wrap.py docs/design/<page>.md` prints nothing; every diagram a `mermaid` fence, each endpoint with `classDef endpoint fill:none`; `uv run pytest tests/test_docs_mermaid_diagrams.py` passes; every box and participant label breaks after its folder: `grep -nE '\[[A-Za-z_.]+/[A-Za-z_./]+\]|participant \w+ as [A-Za-z_./]+/[A-Za-z_.]+\.py *$' docs/design/<page>.md` prints nothing; `uv run --group docs mkdocs build --strict` passes
- [ ] **Review:** a fresh-context subagent on Opus, given only this skill, `homes.md`, the page, the guide pages of the same subject and the modules the page names, held the checklist against the whole page, with no word of which lines changed; its findings inside the agreed edit are fixed, the others reported
