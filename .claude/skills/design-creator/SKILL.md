---
name: design-creator
description: Create or update a design document in docs/design/: when a doc changes, what has one place across the docs, the page and its subjects, the sections it carries (Structure, Platforms, Sequence, Rules), the text and its source, the review by a fresh reader, the checklist.
---

# Design Creator

Creating and updating design documents in `docs/design/`. The pages are
built into the site and reached by link, not from the sidebar.

**The reader builds or changes the framework; they do not use it.**

## When a Doc Changes

**A doc changes only when a participant, a relation or a rule appears or
disappears.** A new argument, method or feature on an existing relation
leaves the page as it was. A feature PR that finds nothing of the three
leaves the design doc alone.

**A page rewritten to this skill is read against the code, not only against
its old text.** The rules the code keeps and the old page never stated are
found there. Each old promise is put to the three questions afresh; having
been a promise is no reason to stay a rule. The rows of the modules it draws
are checked against the code; a row that does not fit is reported, not
followed.

**A rule, an edge or a contract states what the design intends.** Where the
code keeps less, it still states the intent, and the gap is reported as a
bug. A sentence the code keeps nowhere is no intent: it is dropped. A
contract written into `widget-creator` or `modifier-creator` is held to the
same test.

## Across the Docs

**A participant has one home.** A participant has one home Structure across
all the design docs, where its parts are drawn, and every relation no other
page draws as one side of it; another Structure, on this page or another,
names it only as the endpoint of an edge. A module named only in the row of
one of the subject's own boxes has its home there too. `homes.md` beside
this file names each module's home; a change that moves a home, or gives a
module one, edits that table too (`tests/test_design_doc_homes.py`). A
module the page no longer draws as its own box is given another home or `-`.
A module an endpoint names with no row is reported, and gains one. A page
that needs one side of a module whose home is elsewhere draws that side as
edges to the endpoint.

**A module with nothing to write has no home.** A module whose relations and
rules the code already shows, such as the Skia wrapper in `rendering/skia/`,
is drawn on no page as a box of its own; it appears only as an endpoint.

**An endpoint reached only through a hook is named by the hook.** An
endpoint the subject's code reaches only through a hook another package
fills is named by the hook, not by the package: "the design system's
overlay", never "Material". The subject's code does not import that package,
and another package may fill the same hook.

**A rule lives on one page: the page whose story it constrains.** A rule
about one side of a module whose home is elsewhere, such as the focus the
window holds, lives on the page that draws that side's story, not on the
module's home. Every other page leaves it out; a row or a sentence that
needs it links that page.

**A design doc does not point at the guide and does not cite an issue
number.** Write what the pointer would have said. Links between design docs
are fine. Enforced by `tests/test_design_docs_stand_alone.py`.

## The Page

**A page is a module page or a concept page.** A module page draws
the modules homed on it. A concept page states a promise that modules homed
on many pages keep: work on the widget tree runs on the UI thread; a
handler's failure never stops the app. No one of those pages can hold the
paths the promise is kept on. `homes.md` lists the concept pages. A package
the app imports, such as the worker and server functions, has a module
page, even where it serves a concept's promise. Both kinds carry the same
sections, in the same order.

**The outline comes first, and the headings are the outline.** Before any
prose, write the page's tree in the reply: the overview subject with its
modules, then each subject with its level, its sections, its diagrams by
name, and under Structure its boxes. Each level divides its parent on one
axis, with no gap and no overlap, on the whole page; `##`, `###` and `####`
are the nodes and the prose only fills them.

**The `#` title carries no paragraph on any page.** The first subject's
Purpose is the page's.

### A Module Page

**Each diagram draws a module homed on the page.** A story whose boxes are
all endpoints belongs on the page that homes its central module
(`tests/test_design_doc_homes.py`).

**The first subject is the whole, the rest are its parts.** A page whose
subject fits one Structure has one `##`, named as the subject; "Overview"
heads only the first subject of a page with parts. A larger page opens with
an overview subject, with a table of its boxes' roles and the rules that
bind them all. Each `##` after it is one box of the overview, for one of two
reasons:

- A zoom: the box drawn one level finer, the modules of a group or the
  classes of a module. A box is zoomed only when its modules or classes
  talk to each other; otherwise the overview is their home
- An implementation: the module that fills a role on one platform, where it
  has edges or rules of its own. It is drawn at the overview's level

**One subject is drawn at one level.** A subject that needs a finer drawing
than its own level is two subjects. A draft whose subjects (`##`) are
phases, with one participant drawn out in two Structures, is divided by
time, and is redrawn by module; the order the phases carried goes into
Sequence cases. Diagrams per story inside one Structure are not subjects,
and divide nothing.

### A Concept Page

**A concept page has one `##`, named for the concept.** Its Purpose states
the promise. Its stories are the paths the promise is kept on. Its Rules are
what new code keeps so the promise holds.

**A concept page's own box is a shared part.** A shared part is the one
place the code keeping the promise asks or calls, on every platform or on
one, such as `runtime/threading.py`, which says whether code runs on the UI
thread. It has its home on the concept page. Every other box there is an
endpoint, and a story may draw no box of its own.

## The Sections

A design doc carries these sections, in this order. A page with several
subjects nests them under each subject's heading.

| Section | Carries |
| --- | --- |
| Purpose | What the subject is for, in a sentence or two, directly under the subject's heading with no heading of its own. It explains no mechanism and defines no term |
| Structure | The participants and their relations: the diagrams at the participants' level, then a table with a row per participant and its role |
| Platforms | Which module fills a role on each platform. Present only where a role has an implementation per platform |
| Sequence | The orders across participants that the rules rest on, and the stages of a process that runs through three or more participants, one `sequenceDiagram` per case. Present only where the subject has such an order or process |
| Rules | What a person editing these modules must keep, where no docstring of an API they call, override or implement tells them. Present only where the subject has such a constraint |

### Structure

#### Boxes

**The level follows how the subject's code is grouped.** A subject spread
over modules with one role each is drawn at the component level (C4 level
3): a box is a module or a package. A subject inside one module, whose
classes talk to each other, is drawn at the class level (C4 level 4): a box
is a class.

**An overview box is a role, whatever modules fill it.** Modules that fill
one role are one box in every diagram of the first subject: `Row`, `Column`
and `Grid` are one box, the containers. A new member then changes no
overview diagram. The box has the role's edges; how a member keeps the
role's contract is not drawn. A capability only some members have, one the
app can see, such as a container that shows one of its children, makes those
members a box of their own in that capability's story, its row saying what
makes a module one of them. Modules that fill one role on different
platforms are one box too: the in-app bar of Windows and Linux and the
global bar of macOS are one box, the surface. They never run side by side,
so an overview edge holds for the role on every platform. An edge some
implementations lack, or one that lands elsewhere on each, is drawn in the
subject of each implementation that has it, even where both its boxes are
endpoints there.

**An endpoint is a role too.** Modules whose home is elsewhere, and that
play one part in this page's story, are one endpoint box:
`runtime/window.py`, `backends/pyglet/runner.py` and pyglet are "the window"
to a page about drawing a frame. Their homes may differ, though none is this
page. Modules of one part, some homed on this page, are two boxes with the
same edges: the subject's own and an endpoint. The relations inside such a
box are its home page's story and are not drawn; its row names the modules
it holds and links their pages. An endpoint whose home is another page is
drawn as its role, or as the package that page draws (`observable/`). An
edge between two endpoints is drawn only when this page's story passes
through it.

**Modules that play one part in a story are one box, its row naming them.**
In a zoom, a module is drawn on its own in the story where it has an edge
the others lack. No two boxes of one diagram, and no two participants of one
case, hold the same module, an endpoint's included: beside a module drawn on
its own, a group box is the others, though its row says "such as". Two
groups that share a member by definition are drawn in different stories. A
package and one of its modules are never both boxes of one Structure: the
package becomes a group box, its row naming its modules.

An actor outside the code, the human or a thread, may stand beside the
boxes.

#### Edges

**An edge says what passes between two boxes, never how they are built.**
Structure is a `flowchart` whose box is a module, a package or a class at
the subject's level, and whose edge says what passes or why, in words.
Inheritance and holding are in the code, and no `classDiagram` draws them:
that a class subclasses or implements another is never a Structure edge,
though a call it makes or answers across modules is. A hook its base calls
and only some subclasses override, such as the default overlay a window asks
for, is such a call. A hook every widget answers, such as its layout or its
hit test, is the widgets' contract: it is the role's edge, never one
module's. Where a rule or a story needs it, the class's row says it ("an
`Overlay` subclass with the MD3 shortcuts").

No diagram names a function, an argument or a private member. "registers the
menu" survives a renamed method; `register_slot(slot)` does not. A class box
lists no attribute and no method. A call graph is not drawn: a call to a
helper that keeps no state and carries no rule, such as a parse or a clamp,
is the caller's own work, which its code shows.

**An edge carries one relation in a few words.** It names what the relation
is for ("window events", "activates an entry"), not the events or calls that
make it up. A list of events in words is a call list renamed, and grows with
each feature. Edges running the same way between the same two boxes are
often such a list split up ("runs the queues", "settles the focus", "clears
the flags"): name what the relation is for once, and leave the steps to a
Sequence case. Two relations with different purposes stay two edges: "clears
the focus a press left" and "asks for a frame".

No edge runs from a box to itself: a module's act on another widget of its
kind rides on the edge that hands it that widget; an act no edge hands is
the module's own work, which its code shows.

#### Diagrams

**A communication view with several stories is one diagram per story.** How
a mount spreads, how a change reaches the next frame, who links a child to
its parent: each is a story the boxes take part in. Laid on one diagram,
they cross each other and none of them can be followed. Each story gets its
own diagram, under a `####` naming it, and keeps every edge it has. The size
of a diagram is never a reason to drop an edge: a relation the design has is
drawn. A story is something that happens between the boxes. A kind of box is
not a story: what each kind does is its role in the table.

No diagram has a `subgraph`. The wish to group boxes says the diagram tells
more than one story, or that its modules play one part. Split it by story,
or make the modules one box.

**The text about a diagram stands right before it.** Each diagram has a
`####` of its own, named as its story or its case. One sentence under the
`####` says what the story is ("a pointer event, from the backend to the
node that takes it"); the diagram follows. The sentence defines no term and
retells no edge: the boxes are named for what they are, and the participants
table says the rest. A section with one diagram takes no `####`: its
sentence and its diagram stand under the `###`. A story and a Sequence case
that tell the same thing are named apart.

#### The Participants Table

The Module then Role table closes the Structure, a row per box of the
communication view: the index a reader returns to once the stories have
named the boxes. Where the Structure has `####`s, the table has its own,
"The participants". A subject drawn at the classes of one module heads it
Class then Role. A role is one sentence that stays true while features come
and go: "the one path an entry is activated through", not the list of what
the module does today. A class's defining hook may be named in its role ("a
widget with a `build()`").

An endpoint's role says what it is, with a link to each page its modules
have their home on; a module with no home gets no link. A box another
subject on this page already has a row for, its own or an endpoint, ends its
row with that subject in parentheses ("(Overview)"), in place of the links.
An endpoint drawn as another page's package names in its row the files an
edge lands on. The row of an endpoint named by a hook names no module of the
package that fills it, and links that package's page. An endpoint that also
holds modules the subject's code imports names that package's part by the
hook in its row ("a design system's widgets").

A box of several modules has one row naming its modules. Where a new
feature adds a module to the box, as a new widget joins the widgets that
name a colour by its role, the row names two or three with "such as", and
its role says what makes a module one of them; otherwise it names every
module. A module gets a row of its own too
only where a story draws it as a box. The row of an endpoint or of a box of
several modules is one sentence: the role, a colon, the modules, the links.
A row that opens with a module's name is the row of that module's box, the
subject's own or an endpoint drawn as the module; an endpoint's row ends
with its link.

### Platforms

**Platforms says which module fills a role where.** A table, a row per role
that varies, a column per platform, the browser included; each cell names
the module or the subject that fills the role there, with a link where its
home is another page. A platform where nothing of the subject fills the role
says "none", and what does the work there where something does. A rule about
how the implementations share the platforms follows the table. A rule inside
one implementation stays in that implementation's subject. The section is
part of the subject whose box varies, the overview on a larger page. It
covers the subject's own boxes only: an endpoint whose modules differ per
platform names them in its row.

### Sequence

**A Sequence case draws an order a rule rests on, or the stages of a
process.** When a rule holds only because one step comes before another,
across participants, that order is a case, and the rule keeps only what
holds: "A Tab press reaches the innermost `FocusScope` before the Tab stops
are collected", with the window, the scope and the traversal drawn above it.
A process whose stages run through three or more participants, such as a
mount or a frame, is a case too, though no rule rests on it: its order is
spread over as many docstrings, and only the case shows it whole. A message
of such a case names the stage, not the function. A process is no case where
one function's body calls each of its stages in turn, even when the stages
sit in other modules: that body shows the order. A chain, each function
calling the next, and overrides joined by `super()` have no such body. Any
other case is deleted. A rule is never written to keep a case.

A case and a Structure diagram may draw the same relation: the diagram shows
that it exists, the case when it happens.

An order inside one module is no case: the module's code shows it. Where
another module relies on it, it is put to the three questions under Rules,
like any constraint.

Each participant is a box of the subject's Structure or an actor. A module
that calls itself on another instance, as a parent's lifecycle mounts its
child or the bridge starts its successor, is a second participant for that
instance, named with it in parentheses: `widget_lifecycle.py (child)`,
`dev/bridge.py (new process)`. A module called on several widgets by others
stays one participant; the messages say which.

A message goes from one participant to another, in words, like an edge. A
self-message (`W->>W`) and a `Note` are what one module decides inside
itself, and are not drawn. An `alt` draws the branch a rule names; in a
process case, an `opt` draws a stage that runs only sometimes, and an `alt`
the stages that replace each other, a `par` the stages that run at once, and
a `loop` a stage that repeats.

### Rules

**Rules hide in who alone writes a thing, which way the imports go, which
thread or phase runs a thing, which reference keeps a thing alive, and where
a failure stops.** Each is broken without passing an API. These say where to
look. A sentence is a rule by the question below, never by its shape: a fact
reworded to look like a rule is still the fact.

**One question decides where a constraint is written.** Name the person who
would break it, then ask in this order; the first yes is its place.

1. Is it a contract every Widget or Modifier of its kind keeps? The contract
   in `widget-creator` or `modifier-creator`, one line each, beside the
   lines of its kind. Every contract a widget keeps goes there, not only the
   ones broken before
2. Do they call, override or implement an API, by name or by shape, whose
   docstring says it or can say it? That API's docstring, as its contract. A
   module's docstring is no such API. The caller may add a one-line comment
   that it relies on it
3. Otherwise they break it without passing any API: a rule of the design doc

**Two kinds are a rule even when they land in 1 or 2.** A constraint two
people break in different ways, one of them passing no API, is written in
both places: no docstring is in front of that one, and a skill stands alone.
A rule of one package is a rule, whoever breaks it. Any other rule is not
repeated in an API's docstring, and no other contract is repeated in the
design doc. Only what lands in 3, and these two kinds, is called a rule. The
line that keeps a rule may carry a one-line comment saying why it is kept
there (`# a top-level import cycles through material`).

- "`_parent` is written by the children store and the builder only": an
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

**A sentence that is not a rule goes to its place.** What a caller of one
function can observe: the docstring. A docstring that is to carry a sentence
taken off the page is read; a stale one is fixed in the same change. What a
reader of one function can see: the code. A surprise or a limit a user of
the app meets: the guide. The reason a rule was chosen over an alternative:
the issue that decided it, none of the four. One fact can yield two
sentences, the rule for the design doc and the surprise for the guide. Each
sentence of the draft is held against the docstrings of the modules it names
and the guide pages of its subject, open beside it; a sentence either
already says is deleted, a rule excepted, which stays though a module
docstring says it.

A behaviour the reader would predict from the OS or the browser they already
use is written nowhere: not in the guide, which carries only what surprises,
and not in the design doc unless a module relation rests on it. Tab skipping
a hidden panel, a modal that traps Tab and hands focus back, are such
behaviours.

A rule names the participants of the Structure or the code's own names,
private ones included (`_parent`).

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

**One thing keeps one word, and a pair one order.** A box or a group takes
the word the code's docstrings or another page already use for it. A word
coined for a group keeps that meaning on every page. Two terms named
together (a file or a folder) appear in the same order in every sentence,
the title's order when a title names them.

### Source

**Wrap by the rendered width.** A link counts as its text; the URL adds
nothing. Counting the URL breaks a short sentence in two around its link.

**Every diagram is a `mermaid` fence.** It renders on the site and on
GitHub, diffs as text, and a tool that never renders it can still read it.

- `flowchart` for the communication view. A box's label breaks after its
  folder (`widget["widgeting/<br>widget.py"]`). A group box carries its name
  alone. The subject's own boxes keep the theme's fill; every other box, an
  actor included, takes `classDef endpoint fill:none`. A white fill hides
  the label in the dark theme
- `sequenceDiagram` for a Sequence case: a participant's label breaks after
  its folder too (`participant L as widgeting/<br>widget_lifecycle.py`)
- a `text` fence for a small spatial nesting (boxes inside boxes) when the
  drawing *is* the point

A narrow diagram stays legible when the viewer scales it down.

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

Name the files it may read: this skill file, the page, the guide pages of
the same subject, and the modules the page names. It reads the modules to
check each rule, each row and each relation against the code.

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
heading renamed, subjects reordered or split) changes the outline the user
saw, on a page rewritten whole too: it is reported as a proposal, with the
sentence that would change. A finding on a passage the user wrote changes
the flagged words only.

A page the agent passes is not finished; a page it has not read is not
reviewed.

## Checklist

- [ ] The change adds or removes a participant, a relation or a rule; a change with none of the three leaves the page alone
- [ ] No link into `docs/guide/`, no issue number: `uv run pytest tests/test_design_docs_stand_alone.py`
- [ ] The outline was written in the reply before the edit; every heading in the diff is one of its nodes; `grep -n '^##' docs/design/<page>.md`, read top to bottom, shows each subject's Structure, then its Platforms, its Sequence and its Rules where it has them, and divides on one axis at each level
- [ ] The `#` title has no paragraph; each Purpose is a sentence or two that explains no mechanism and defines no term; each diagram has its own `####` with one sentence before it saying what the story is, defining no term and retelling no edge, except the one diagram of a section, which stands under the `###`; the Module/Role table closes the Structure, under its own `####` where the Structure has them
- [ ] Each subject's Structure is at one level, modules or packages, or the classes of one module; a `flowchart` for communication, one per story where several stories cross, no relation of the design left out; no `classDiagram`: `grep -n classDiagram docs/design/<page>.md` prints nothing; every box has a row, its role one sentence
- [ ] Each overview box is a role; modules that fill one role are one box in every diagram of the first subject, with the role's edges and none for how a member keeps the role's contract; members with a capability the app can see that the others lack are a box of their own only in that capability's story; a box is zoomed only where its modules or classes talk to each other; modules that fill one role on different platforms are one box, with a `### Platforms` table naming them; an overview edge of such a box holds on every platform
- [ ] Each endpoint is a role, modules playing one part in the story merged into one box with its row naming them and linking each of their home pages; an edge joins two endpoints only where the page's story passes through it; in each diagram, no relation is split into its steps across edges running the same way between two boxes; no `subgraph`: `grep -n subgraph docs/design/<page>.md` prints nothing; no two boxes of one diagram hold the same module; no package box beside a box of one of its modules; an endpoint reached only through a hook is named by the hook, its row naming no module of the package that fills it
- [ ] A concept page is listed in `homes.md`, has one `##` named for the concept, its Purpose the promise; each of its own boxes is a shared part; on a module page each diagram draws a module homed on the page: `uv run pytest tests/test_design_doc_homes.py`
- [ ] No function name, argument or private member on an edge or in a message: `grep -nE -- '-- "[^"]*(\(|[a-z]_[a-z]|\b_[a-z])' docs/design/<page>.md` prints nothing, and every message line of each `sequenceDiagram` is read; each edge label is one relation in a few words
- [ ] No self-message and no `Note`: `grep -nP '^\s*(\w+)-+>>[+-]?\1\s*:|^\s*Note ' docs/design/<page>.md` prints nothing; every case is an order a rule rests on, or a process through three or more participants whose stages no one function's body calls in turn; every Sequence participant is a box of the Structure or an actor
- [ ] Each rule that rests on an order across participants has that order as a case under Sequence, and so does each process whose stages run through three or more participants and no one function's body calls in turn; the rule states what holds, not the steps
- [ ] Each rule was put to the three questions in order and landed in 3, or is broken by two people one of whom passes no API, or is a rule of one package; each sentence that landed in 1 or 2 is moved there, and no case or fact was reworded to look like a rule; each rule, each edge and each contract written states what the design intends, kept by the code somewhere, each gap reported as a bug; each docstring that took a sentence was read and, if stale, fixed; each sentence held against the docstrings and the guide, open beside the draft, and what either already says deleted; a Widget or Modifier contract is in its skill
- [ ] No reason, no alternative, no history: `grep -nwE 'because|since|so that' docs/design/<page>.md`, every hit read, every reason deleted
- [ ] One fact per sentence; no two that stand alone joined by "and" or a colon
- [ ] Each pair of terms in one order on the whole page and in every text of the change: grep for each pair
- [ ] Lines wrap by the rendered width, a link counted as its text: `uv run python scripts/docs/check_wrap.py docs/design/<page>.md` prints nothing
- [ ] `uv run pytest tests/test_docs_mermaid_diagrams.py` passes; every box and participant label breaks after its folder: `grep -nE '\[[A-Za-z_.]+/[A-Za-z_./]+\]|participant \w+ as [A-Za-z_./]+/[A-Za-z_.]+\.py *$' docs/design/<page>.md` prints nothing
- [ ] `uv run --group docs mkdocs build --strict` passes
- [ ] A fresh-context subagent on Opus, given only this skill, the page, the guide pages of the same subject and the modules the page names, held the checklist against the whole page, with no word of which lines changed; its findings inside the agreed edit are fixed, the others reported
