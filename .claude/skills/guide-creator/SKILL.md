---
name: guide-creator
description: Create or update a guide page in docs/guide/: what a guide carries, sample and screenshot requirements, linking between pages, the checklist.
---

# Guide Creator

Creating and updating guides in `docs/guide/`.

## What to Write

**The reader uses the framework; they do not build it.** A guide answers *how
do I do this* and *what will surprise me*. Design rationale belongs in
`docs/design/`.

**What the reader arrives with decides the page's kind.** A reader with a
problem ("tell the screen a worker finished") looks it up in reverse, on a
*task page* whose title is the problem. A reader with a name ("how is `popup`
used") looks it up forward, on a *name page* whose title and headings are
names; a section index that lists names leads to name pages. Where a rule
below holds for one kind only, it says so.

**The page covers what the app author writes and what they see in the
running app.** It explains no internals the author does not touch: "a
snackbar appears for each file", not "the `Topic` holds no value".

### What belongs on the page

**A fact lives where `CONTRIBUTING.md`, "Where a fact lives", puts it.** One
fact can yield a rule for the design doc and a surprise for the guide:
"alignment is written on the container" and "the alignment written is the
container's, not the widget's". What the design doc or a docstring already
says is deleted from the page; keep both open beside the draft. A docstring
counts only where the API reference renders it: a package with no reference
page gets one before the page leans on it.

**A behaviour the reader would predict from the OS or the browser is written
nowhere.** Tab skipping a hidden panel is such a behaviour.

**A name page carries, per name, when to use it, one round of use with its
screenshot, and the surprises.**

Cut on sight:

- a behaviour the Material Design 3 spec defines (a shape morph, a state
  layer), unless the reader must do something to get it
- internal mechanics ("two cells would need an echo guard")
- doctrine ("a widget's value type follows its primary input mechanism")
- why a parameter exists at all
- a table of a function's parameters, or a section walking its signature;
  the API reference lists them. Where no reference renders a setting (a
  pytest marker's arguments, a `pyproject.toml` key), the page's chooser
  lists every value once: it is the reference
- instructions to the coding agent; `skills/` carries those

**Keep the symptom where a rationale would have gone.** "The field ends up
reformatting itself under the user's cursor", not "two observables describing
one thing". Reach for the exact form only where the picture would be wrong.

### The example

**The scene is decided first, as the problem the reader has.** Name the
moment the reader is stuck without the tool, in a scene every reader has met:
a worker thread finishes a file, and no handler of the screen is running to
show the snackbar. A Save button whose handler could show the snackbar on its
next line poses no problem, and the reader asks why the page exists.

**On a name page the scene is one sentence: when to use it**, naming a
situation ("a menu button that opens its menu"), not a category.

**The page rests on nothing its section treats as optional.** A page that
explains events through a ViewModel loses the reader who never adopted one.

**A step shows the tool's lines; what the sample builds around them stays in
the sample.** The button that triggers the call and its handler are not where
the reader was stuck. Each step says what its lines do, and the steps
together solve the scene's problem.

### The structure

**The headings are the spine, and the outline comes first.** Before any
prose, write the outline in the reply and mark each level with one shape. The
reader's question at that level decides it. "Then what?" makes a *sequence*:
the reader does every sibling in order, the headings are the steps, and none
is missing (`## 1. Mark the function`, `## 2. Report progress`). "Which one?"
makes a *set*: the reader does one sibling, the headings are choices on one
axis, no two overlap, and a line or a table picks among them (`@nv.worker`
or `@nv.server`). A sequence's
headings are numbered and a set's are not; a level with one step takes no
number. A set whose choices are a few lines each is tabs, not headings.
Where every choice also applies at more than one scope (one test, a file,
the suite), the scope is one section after the set, not a choice in it.

**A heading of a sequence names one action, and its section carries that
action alone.** An action is one thing the reader sets out to do, not one
line: declaring a `Topic` and calling `publish()` are one step, "Publish the
event".

**A step's ways sit under that step.** A way that outgrows a sentence or two
becomes a heading one level below the step (`### Reorder`, then `#### Over a
Stack`). After the round come the "If …" headings, then reference such as a
dictionary or a cross-product table, then Next Steps.

**A heading names the reader's task in the words of the page's subject, not
of the example.** "Test a method of the ViewModel", not "Test what Delete
does" on a page about testing. **On a name page, the looked-up headings are
the names as written in code** (`## popup`), and each heading below names one
aspect ("Placement", "Let input through").

**The page says what the reader must add.** Of what the framework does on
its own, it names only what a reader would otherwise write again, at the step
where they would write it: "a screen pushed as an intent stays open across a
hot reload" beside the `push()` call, not a table of what a save keeps. A
section about a fix opens with what is seen or heard without it, then gives
the fix. A default that waits for the reader to act, such as a timer the test
fires, is something the reader must do: what is seen without the action,
then the action.

**A dictionary closes the page; a model opens its part.** A table that
enumerates a vocabulary (every gesture) is the page's last section before
Next Steps, after the "If …" headings. A table that carries the reader's
model, by which they see whether they must act (where a write is already
grouped and where it is not, on the `batch()` page), opens the part it
belongs to.

**Facts that are a cross product go in one table**, in a section of its own
after the "If …" headings ("Where each icon shows"). Each way's section
carries only how to do it; a sentence that restates a cell is deleted.

### Surprises

**A surprise is a message before it is a page.** Before a surprise goes on a
page, ask whether the framework could see the mistake when it happens, with
a check it has or one it could add: a `State` holding a numpy array sees `==`
return an array. Then the fix is a warning or an error that names the fix,
and the page says nothing of the mistake. A small message goes into the same
PR. A large one gets an issue: the page keeps its entry until the message
ships, then drops it. A message the framework already gives without the fix
gets the fix the same way.

**What the framework cannot report stays, in the shape of what the reader
sees:**

| What it is | Where | Form |
| --- | --- | --- |
| a fact of the model that shapes the reader's design: an equal write calls nobody | the step where it takes effect, else the way's section | a sentence or two after the action, as what they see |
| something to do or avoid at the line they write, which no run catches | a callout in that step | at most two on a page |
| a fact of one widget or setup, or a way to another behaviour than the default | the way's section, or a case below it | a heading when it runs a few lines, else a sentence |
| a failure nobody in the app can see: the OS drops it silently | an "If …" heading after the round | the symptom as the heading; what they see, then the fix |
| a failure the framework shows itself: a banner, a console line | the step where it happens | at most a sentence; the message is quoted, not explained |
| a message another tool owns: a type checker's error | an "If …" heading after the round | the message in the reader's words ("If a type checker rejects a fake") |
| nothing happening, where the framework cannot tell it from intent | the step where it takes effect | a sentence |
| a limit the reader plans around before writing code | the opening, or the step it limits | a sentence, linking the page that covers what it refuses |

### The opening

**The opening says what the thing is**, in one or two sentences of prose,
then the first heading. No code block, no summary of the page, no remark a
section will make again. Where that sentence does not carry the intent, say
when the reader is stuck and how this gets them out.

**A page whose title is the reader's problem says what it shows** ("This
page shows how to test a ViewModel"), how in one more sentence, then the
first step.

### Code and diagrams

**The page lists the whole sample nowhere.** Each step shows the lines it
adds; the page names the sample's path once.

**A sentence or two comes before every code block**, saying what the reader
does and what the block shows. What surprises goes after the block.

**A snippet is code the reader would write in their own app.** Real calls
(`filter(str.isdigit)`), not an invented helper; never code written the
wrong way, not even as a "before". Work outside the subject may be a marked
stand-in (`time.sleep(0.5)  # stand-in for importing one file`).

**A comment marks what the page teaches** (`# on the worker thread`).

**A line of a sample reads the same on every page that shows it**, its
comment included.

**Every snippet runs**, the inline ones too, and type-checks under `uv run
mypy` beside the sample. A fragment continues the block just above it; a
snippet in another section is whole, such as a complete test function.

**Who calls what, and when, is a `mermaid` `sequenceDiagram`**, where the
framework calls the reader's code later or on another thread. It starts from
the user's action ("You: press Import"), ends at what they see, and notes
where the thread changes. `tests/test_docs_mermaid_diagrams.py` checks the
syntax `mkdocs build --strict` does not.

### Sentences

**A sentence names the line the reader writes.** "The import publishes the
file name" names `publish`; "your logic says what happened" names nothing.
Everyday words; no word pair coined for the page. A term the reader has not
met on an earlier page is replaced by what they write or see: not "the
backend" or "marshal", but "the app's window" or "the write lands on the
test thread".

**The page describes the framework as it is**: no "used to", "now" or "no
longer". A change belongs in the release notes.

**Short sentences, one fact each.** "The value must be an `int`", not "It is
important to note that…". Two facts that would each stand alone, joined by
"and" or a colon, become two sentences; an action with its result is one
fact. A fact is repeated only where two places are far apart. A sentence
opening with "Note that" is rewritten as the symptom and the next action.

**A pair keeps one order** on the whole page (a file or a folder), the
title's order when a title names them. Grep for each pair.

**Within a section, what it does before how, the concrete before the
abstract.**

**Wrap by the rendered width**: `scripts/docs/check_wrap.py` counts a link
as its text.

## Widget Showcase Pages

`docs/guide/design-system/material_widgets.md` is a name page held to its
minimum. Per widget: one sentence of what it is, a screenshot, the API
Reference link. Everything else goes in the class docstring; check that it
renders:

```bash
uv run mkdocs build --strict -d /tmp/site
grep -c 'id="nuiitivet.material.<Name>"' /tmp/site/api/material/index.html
```

A module-level constant does not render; never point a guide at one. Do not
name a widget the project does not publish.

## Guide Kinds

A page's samples sit under `samples/`, in a folder named as the page's
folder under `docs/guide/` (`samples/layout/` for `docs/guide/layout/`). A
page about what is seen takes screenshots through the harness. A page about
behaviour or tests takes none.

A `mermaid` diagram is not a screenshot. A page about what is heard, not
seen, takes none. A hub page
(`docs/guide/concurrency.md`) only routes: its chooser table is the content,
with no sample and no code. A hub that is a section's `index.md` lists its
rows in the section's reading order, and its Next Steps names the first page.

## Sample Code

Every code example is backed by a complete, runnable sample.

- On a page that takes screenshots: supports the harness,
  `main(png_path: str = "")`.
- Imports only `import nuiitivet.material as nv`, every symbol as
  `nv.<Name>` (`tests/test_public_imports.py`). Guide code blocks make the
  sample's calls, with the literal the reader pictures for a value the block
  does not define (`nv.Desktop.open("exports/report.txt")`).
- The root is a module-level `def build_root() -> nv.Widget:` passed uncalled,
  `nv.Window(content=build_root)`, so hot reload can rebuild it
  (`docs/guide/coding_agent/hot_reload.md`,
  `tests/test_samples_root_factory.py`). A sample about an object made in
  `main()` passes a `lambda` made in `main()` instead.
- Launch every new or changed sample under `python -m nuiitivet.dev run`,
  edit the UI, and confirm the edit lands in `reload_log` or `describe_tree`.
- A way the sample does not take is backed by a test that runs its snippet
  (`tests/<area>/test_guide_<page>.py`).
- On a testing page, a snippet that is a test runs as written in
  `tests/testing/test_guide_<page>.py`, unannotated like an app's suite.
  mypy does not check its body, so running it is the check.

## Screenshots (pages about what is seen)

1. Add the sample to `SAMPLES` in `scripts/docs/render_layout_images.py`:
   `("samples/<topic>/basic_usage.py", "<topic>_basic.png")`
2. Run `uv run scripts/docs/render_layout_images.py`
3. Verify the image lands in `docs/assets/`
4. Embed it: `![Basic Usage](../../assets/<topic>_basic.png)`

## Linking Between Pages

**"Next Steps" is the reading order**: the next page in the section's
`index.md`, plus the section overview, nothing else. The reading order is
the order of use, a reference page last.

**A body link earns its sentence**: where the page stops short and names
what continues, or where it leans on a section elsewhere (link the anchor).
No reciprocal link and no "See also" callout.

**When both sides need routing, route through a hub** that each tool page
links up to at most once.

**A concept has one entrance; a lookup (an index, a chooser) has many.**

A new page goes in the `nav` of `mkdocs.yml` and in the section `index.md`
reading order; then fix the Next Steps of the page it now follows.

## Review by a Fresh Reader

Before the draft reaches the user, fresh subagents review the whole page:
first one reading as a user, then one holding the checklist. Run each on Opus
(`model: "opus"`). Tell neither which lines changed.

### Reading as a user

Give it the page and nothing else. Ask, after one reading:

1. What the feature does, in its own words.
2. When an app needs it: the scene, the problem it solves.
3. What it would write to use it in its own app.
4. Each sentence it read twice or stumbled on.
5. Each sentence or code line it could delete without losing anything.

Where answers 1 to 3 differ from the scene and the feature decided first, the
page says something the author did not mean. Fix that, and the stumbles and
deletions, before the next review.

### Holding the checklist

It may read this skill, the page, the docs pages a reader has passed before
it, and the reference of the symbols the page names, written to a file first
(`uv run python scripts/docs/print_reference.py RasterSurface Image > <file>`).
Every other path is off limits: with `src/` open, it fills each gap from the
code. A fact the reference carries is not missing from the page; a sentence
that repeats the reference is a miss.

Ask it to hold every checklist item against the whole page and report each
miss by heading and sentence. Fix findings inside the agreed edit. Report a finding
that changes the page's shape as a proposal, with the sentence that would
change. On a passage the user wrote, change only the flagged words.

## Checklist

- [ ] Page kind chosen by what the reader arrives with (What to Write)
- [ ] What the author writes and sees, no internals they do not touch (What to Write)
- [ ] Nothing from "Cut on sight"; no OS or browser behaviour (What belongs)
- [ ] Nothing the design doc or a docstring already says (What belongs)
- [ ] Scene named first: a problem every reader met, needing the tool (The example)
- [ ] Steps show the tool's lines only; nothing optional assumed (The example)
- [ ] Outline in the reply before the edit, each level sequence or set (The structure)
- [ ] `grep -n '^#' <page>` read top-down: no missing step, no overlap (The structure)
- [ ] Each step one action, its ways under it; then If, reference, Next Steps (The structure)
- [ ] Sequence headings numbered, set headings not (The structure)
- [ ] Headings name the task in the subject's words; name pages use names (The structure)
- [ ] Only what the reader adds; framework work named where they would rewrite it (The structure)
- [ ] Dictionaries last; a table carrying the model opens its part (The structure)
- [ ] Each surprise asked first for a message: small in this PR, large an issue (Surprises)
- [ ] Each remaining surprise placed by the table; at most two callouts (Surprises)
- [ ] Opening says what it is, in prose, with no summary (The opening)
- [ ] No full listing; a sentence before every code block (Code and diagrams)
- [ ] Every snippet executed and type-checked, inline ones too (Code and diagrams)
- [ ] `uv run pytest tests/test_docs_mermaid_diagrams.py` passes (Code and diagrams)
- [ ] Each sentence names the line written (Sentences)
- [ ] One fact per sentence; each pair in one order, grepped (Sentences)
- [ ] `uv run python scripts/docs/check_wrap.py <page>` prints nothing (Sentences)
- [ ] Sample runs, imports only `nv`, root uncalled, hot-reloads live (Sample Code)
- [ ] Screenshots as Guide Kinds says (Guide Kinds, Screenshots)
- [ ] Nav, index order and Next Steps as Linking says (Linking)
- [ ] `uv run mkdocs build --strict` passes
- [ ] Both fresh-reader reviews ran on Opus; findings fixed or reported (Review)
