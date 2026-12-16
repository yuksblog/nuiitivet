# Material

## Overview

Material is the design system the framework ships. It gives an app the MD3
theme, controls, dialogs and motion on top of the core widgets.

### Structure

#### A control shows its focus

A focus change on a Material control, from the core's interaction to the
ring the control draws.

```mermaid
flowchart LR
    interaction[the core interaction]
    iw["material/<br>interactive_widget.py"]
    lists["material/<br>lists.py"]
    menu["material/<br>menu.py"]
    inputs[the text inputs]
    editable[the editable text]
    ringers[the ring drawers]
    mtheme[the Material theme]
    theme[the core theme]

    interaction -- "each focus change, with its source" --> iw
    iw -- "hands a focus change on" --> lists & menu
    iw -- "asks whether its ring shows" --> menu & inputs
    inputs -- "read how their editable text was focused" --> editable
    iw -- "asks for the shape its layer and ring follow" --> inputs
    ringers -- "draw a ring of their own shape with the base's ring" --> iw
    iw -- "names the ring's colour by its role" --> mtheme
    iw -- "resolves the ring's colour in the theme above it" --> theme

    classDef endpoint fill:none
    class interaction,editable,theme endpoint
```

#### A text input takes the pointer

A pointer over a text field or a search bar, from the core's interaction to
the editable text inside it.

```mermaid
flowchart LR
    interaction[the core interaction]
    inputs[the text inputs]
    editable[the editable text]

    interaction -- "asks which cursor shows over them" --> inputs
    interaction -- "calls back on a press" --> inputs
    inputs -- "route presses and the focus into their editable text" --> editable

    classDef endpoint fill:none
    class interaction,editable endpoint
```

#### A key activates a control

A key on a focused Material control, from the core's interaction to the
click it activates.

```mermaid
flowchart LR
    interaction[the core interaction]
    bar[the menu bar]
    iw["material/<br>interactive_widget.py"]

    interaction -- "the keys of the focused control" --> iw
    iw -- "activates the click on Space and Enter" --> interaction
    bar -- "hands the keys a title does not take to the base" --> iw

    classDef endpoint fill:none
    class interaction,bar endpoint
```

#### A state layer follows a control's state

A hover, a press or a focus on a Material control, from the base that draws
the state layer to the colour it is drawn in.

```mermaid
flowchart LR
    iw["material/<br>interactive_widget.py"]
    layered[the layered controls]
    mtheme[the Material theme]
    theme[the core theme]

    iw -- "asks how strong the state layer is" --> layered
    iw -- "names the state layer's colour by its role" --> mtheme
    iw -- "resolves the state layer's colour in the theme above it" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### The menu bar builds its titles

A title of the in-app menu bar, from the bar to the base it is built on.

```mermaid
flowchart LR
    bar[the menu bar]
    iw["material/<br>interactive_widget.py"]

    bar -- "builds each title on the base, with its click, its hover and its colours" --> iw

    classDef endpoint fill:none
    class bar endpoint
```

#### A control hears a press

A pointer press, from the core's interaction to the controls that follow
its start and its end.

```mermaid
flowchart LR
    interaction[the core interaction]
    pressers[the press followers]

    pressers -- "hand the base their press and release handlers" --> interaction
    interaction -- "calls back on a press and a release" --> pressers

    classDef endpoint fill:none
    class interaction endpoint
```

#### A control draws its surface

A paint of a Material control, from the base that draws the container, the
layer and the ring to the controls that draw them in their own shape.

```mermaid
flowchart LR
    iw["material/<br>interactive_widget.py"]
    buttons["material/<br>buttons.py"]
    rail["material/<br>navigation_rail.py"]
    datepicker["material/<br>date_picker.py"]
    lists["material/<br>lists.py"]
    menu["material/<br>menu.py"]
    search["material/<br>search.py"]
    selection["material/<br>selection_controls.py"]
    slider["material/<br>slider.py"]
    textfields["material/<br>text_fields.py"]
    box[the box]

    iw -- "draws the container, the border and the children through its box" --> box
    iw -- "has the container and the state layer drawn in the control's shape" --> buttons & rail
    iw -- "has the border drawn in the button's shape" --> buttons
    datepicker & lists & menu & search & selection & slider & textfields -- "read whether the ring shows, for their own drawing" --> iw
    buttons & datepicker & lists & menu & rail & selection & slider -- "read how strong the state layer is, for their own drawing" --> iw
    datepicker & rail -- "draw a ring of their own in the base's ring colour and size" --> iw

    classDef endpoint fill:none
    class box endpoint
```

#### A control's style sets its layer and ring

A control's style, from the style it takes to the strengths and the ring
the base draws with.

```mermaid
flowchart LR
    iw["material/<br>interactive_widget.py"]
    buttons["material/<br>buttons.py"]
    buttongroup["material/<br>button_group.py"]
    chip["material/<br>chip.py"]
    lists["material/<br>lists.py"]
    menu["material/<br>menu.py"]
    splitbutton["material/<br>split_button.py"]

    buttons & buttongroup & chip & lists & menu & splitbutton -- "set the state layer's strengths from their style" --> iw
    lists -- "sets the ring's colour and size from its style" --> iw
```

#### A control reports its reach

What a Material control draws past its rect, from the control to the
containers above that bound it.

```mermaid
flowchart LR
    iw["material/<br>interactive_widget.py"]
    buttons["material/<br>buttons.py"]
    datepicker["material/<br>date_picker.py"]
    rail["material/<br>navigation_rail.py"]
    search["material/<br>search.py"]
    slider["material/<br>slider.py"]
    splitbutton["material/<br>split_button.py"]
    textfields["material/<br>text_fields.py"]
    box[the box]
    reach[the paint reach]

    iw -- "widens its box's reach by the ring" --> box
    buttons & datepicker & rail & search & slider & splitbutton & textfields -- "report what they draw past their rect" --> reach

    classDef endpoint fill:none
    class box,reach endpoint
```

#### A selection control toggles

A click on a checkbox, a radio button or a switch, from the control to the
core toggle that flips its value.

```mermaid
flowchart LR
    selection["material/<br>selection_controls.py"]
    toggle[the core toggle]

    selection -- "toggles and writes its value through the core toggle" --> toggle

    classDef endpoint fill:none
    class toggle endpoint
```

#### A selection control names its role

A checkbox, a radio button or a switch, from the role it names to the core
toggle that announces it.

```mermaid
flowchart LR
    selection["material/<br>selection_controls.py"]
    toggle[the core toggle]

    selection -- "names the role the core toggle announces" --> toggle

    classDef endpoint fill:none
    class toggle endpoint
```

#### A slider is dragged

A drag or a press on a slider's track, from the core's interaction to the
slider that takes it.

```mermaid
flowchart LR
    slider["material/<br>slider.py"]
    interaction[the core interaction]

    slider -- "takes drags and track presses through nodes of its own" --> interaction

    classDef endpoint fill:none
    class interaction endpoint
```

#### A control's parts are one Tab stop

A Tab press, from the core's traversal to the one stop a control's parts
make.

```mermaid
flowchart LR
    rovers[the roving controls]
    interaction[the core interaction]

    rovers -- "make their parts one Tab stop" --> interaction

    classDef endpoint fill:none
    class interaction endpoint
```

#### A menu is shown

A menu, from the code or the bar that shows it to the menu.

```mermaid
flowchart LR
    code[the app's code]
    bar[the menu bar]
    menu["material/<br>menu.py"]

    code -- "builds a menu, inline or for a popup" --> menu
    bar -- "shows a menu under each title" --> menu

    classDef endpoint fill:none
    class code,bar endpoint
```

#### A menu takes and roves the focus

A menu's focus, from the open that may take it to the items it roves and
the close that clears it.

```mermaid
flowchart LR
    menu["material/<br>menu.py"]
    interaction[the core interaction]
    window[the window]
    overlay[the core overlay]

    menu -- "finds whether it sits on an overlay" --> overlay
    menu -- "reads how the user opened it" --> window
    menu -- "roves its items through a scope" --> interaction
    menu -- "clears the focus it holds" --> window
    window -- "offers it Escape as a back action" --> menu

    classDef endpoint fill:none
    class interaction,window,overlay endpoint
```

#### A menu opens a submenu

A submenu, from the item it is anchored to until it closes.

```mermaid
flowchart LR
    menu["material/<br>menu.py"]
    overlay[the core overlay]
    clock[the clock]

    menu -- "shows a submenu anchored to its item" --> overlay
    menu -- "polls whether a submenu stays open" --> clock

    classDef endpoint fill:none
    class overlay,clock endpoint
```

#### An app gets the Material theme

A Material app, from its construction to the theme it hands the core app.

```mermaid
flowchart LR
    code[the app's code]
    harness[the test harness]
    mapp["material/<br>app.py"]
    mtheme[the Material theme]
    coreapp[the core app]

    code -- "runs an app with its main window" --> mapp
    harness -- "builds a Material app and window by default" --> mapp
    mapp -- "makes the MD3 theme by default" --> mtheme
    mapp -- "hands the core app its theme and its main window" --> coreapp

    classDef endpoint fill:none
    class code,harness,coreapp endpoint
```

#### A window gets the Material defaults

A window, from its construction to the background, the overlay and the
navigator Material makes for it.

```mermaid
flowchart LR
    code[the app's code]
    harness[the test harness]
    window[the window]
    mwindow["material/<br>window.py"]
    mtheme[the Material theme]
    moverlay[the Material overlay]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]

    code -- "opens a window" --> mwindow
    harness -- "builds a Material app and window by default" --> mwindow
    window -- "asks for the default overlay and navigator" --> mwindow
    mwindow -- "makes the window's overlay" --> moverlay
    moverlay -- "makes its layer composer" --> mtrans
    mwindow -- "makes the root navigator" --> mnav
    mwindow -- "makes the navigator's composer" --> mtrans
    mwindow -- "names its background by a colour role" --> mtheme
    mwindow -- "hands the core window its background" --> window

    classDef endpoint fill:none
    class code,harness,window endpoint
```

#### A navigator gets the MD3 page transition

A navigator, from its construction to the page transition and the composer
it moves its routes with.

```mermaid
flowchart LR
    code[the app's code]
    navigator[the core navigator]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]

    code -- "nests a navigator of its own" --> mnav
    navigator -- "asks for the default transition" --> mnav
    mnav -- "makes its layer composer" --> mtrans
    mnav -- "hands the core navigator its composer" --> navigator

    classDef endpoint fill:none
    class code,navigator endpoint
```

#### A Material theme is built

A Material theme, from the seed colour and the form factor the code picks to
the theme that holds its extensions.

```mermaid
flowchart LR
    code[the app's code]
    mtheme[the Material theme]
    colorlib[the colour library]
    generic[the generic palettes]
    theme[the core theme]

    code -- "builds a theme from a seed colour" --> mtheme
    code -- "builds a form factor" --> mtheme
    mtheme -- "solves the colour scheme of the seed" --> colorlib
    mtheme -- "fills each generic widget's palette with roles" --> generic
    mtheme -- "returns a theme holding the extensions" --> theme

    classDef endpoint fill:none
    class code,colorlib,generic,theme endpoint
```

#### A colour role is named and resolved

A colour role, from the widget that names it to the colour the theme above
the widget holds for it.

```mermaid
flowchart LR
    rolenamers[the role-naming widgets]
    mtheme[the Material theme]
    theme[the core theme]

    rolenamers -- "name a colour by its role" --> mtheme
    theme -- "asks a role for its colour" --> mtheme
    mtheme -- "reads its extension in the theme above a widget" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### A widget takes its look

A Material widget's style, from the style the code gives it to the theme it
falls back on.

```mermaid
flowchart LR
    code[the app's code]
    slotreaders[the slot-reading widgets]
    classthemed[the class-themed widgets]
    buttons["material/<br>buttons.py"]
    unthemed[the unthemed widgets]
    toolbar["material/<br>toolbar.py"]
    styles[the Material styles]
    mtheme[the Material theme]
    theme[the core theme]

    code -- "builds a style from a preset" --> styles
    code -- "gives a widget its style" --> slotreaders & classthemed & buttons & unthemed & toolbar
    slotreaders & classthemed & buttons & toolbar -- "read the theme above them" --> theme
    classthemed & buttons & toolbar -- "ask their style class for the theme's style" --> styles
    slotreaders -- "read the theme's style of their kind" --> mtheme
    slotreaders & unthemed -- "take their style class's default" --> styles
    styles -- "read the theme's style of their kind" --> mtheme
    mtheme -- "builds the default style of an empty slot" --> styles

    classDef endpoint fill:none
    class code,theme endpoint
```

#### A host styles its parts

A style a host derives, from the host to the parts it hands it to.

```mermaid
flowchart LR
    bar[the menu bar]
    toolbar["material/<br>toolbar.py"]
    buttons["material/<br>buttons.py"]
    tipbox[the tooltip modifier]
    styles[the Material styles]

    bar -- "derives its Material styles from its palette" --> styles
    toolbar -- "hands each button it hosts a style of its scheme" --> buttons
    toolbar -- "finds a button inside its tooltip" --> tipbox

    classDef endpoint fill:none
    class bar,tipbox endpoint
```

#### A style names and resolves its colours

A style's colour, from the role it names to the colour a theme resolves it
to.

```mermaid
flowchart LR
    styles[the Material styles]
    mtheme[the Material theme]
    theme[the core theme]

    styles -- "name each colour by its role" --> mtheme
    styles -- "resolve their colours in a theme" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### A control's size follows the device

A control's measure, from its size to the form factor of the theme above
it.

```mermaid
flowchart LR
    sized[the sized controls]
    densitystyles[the density-checked styles]
    mtheme[the Material theme]

    sized -- "read the form factor where they measure" --> mtheme
    densitystyles -- "check a density step" --> mtheme
```

#### A surface stands at an elevation

A surface's shadows, from its elevation level to the box that draws them.

```mermaid
flowchart LR
    code[the app's code]
    raised[the raised surfaces]
    mtheme[the Material theme]
    shadow["rendering/<br>shadow.py"]
    box[the box]

    code & raised -- "turn an elevation level into shadow layers" --> mtheme
    mtheme -- "builds the shadow layers of each elevation" --> shadow
    code & raised -- "give the layers to a box" --> box

    classDef endpoint fill:none
    class code,shadow,box endpoint
```

#### A widget paints a colour of its own

A colour a widget paints itself, from its style to the theme it resolves
in.

```mermaid
flowchart LR
    resolvers[the colour resolvers]
    theme[the core theme]

    resolvers -- "resolve a colour in the theme above them" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### A colour is kept until the theme changes

A colour a control resolves once, from its first paint to the next theme
change.

```mermaid
flowchart LR
    buttons["material/<br>buttons.py"]
    selection["material/<br>selection_controls.py"]
    theme[the core theme]

    buttons & selection -- "keep a resolved colour until the theme changes" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### A text or an icon is shown

A text or an icon, from the widget that shows it to the type scale it is
set in.

```mermaid
flowchart LR
    code[the app's code]
    recolouring[the recolouring controls]
    labelled[the labelled controls]
    textfields["material/<br>text_fields.py"]
    snackbar["material/<br>snackbar.py"]
    bar[the menu bar]
    errorcard[the reload error card]
    text["material/<br>text.py"]
    icon["material/<br>icon.py"]
    coretext[the core text]

    code & recolouring & labelled -- "show a text or an icon" --> text & icon
    textfields -- "shows its icons" --> icon
    bar -- "shows each title as a text" --> text
    errorcard -- "shows its texts" --> text
    snackbar -- "shows its message as a core text" --> coretext
    recolouring & labelled -- "set the type scale of a label" --> coretext
    bar -- "sets the type scale of a title" --> coretext

    classDef endpoint fill:none
    class code,bar,errorcard,coretext endpoint
```

#### A text or an icon takes its style

A text's or an icon's style, from the widget that gives or replaces it to
the theme it falls back on and the core text that reads it.

```mermaid
flowchart LR
    recolouring[the recolouring controls]
    labelled[the labelled controls]
    bar[the menu bar]
    text["material/<br>text.py"]
    icon["material/<br>icon.py"]
    textstyle["material/styles/<br>text_style.py"]
    iconstyle["material/styles/<br>icon_style.py"]
    mtheme[the Material theme]
    coretext[the core text]
    theme[the core theme]

    recolouring & labelled -- "build the text and icon styles of their parts" --> textstyle & iconstyle
    recolouring -- "recolour a text or an icon by replacing its style" --> text & icon
    bar -- "colours its titles with a Material text style" --> textstyle
    text -- "reads the theme above it" --> theme
    text & icon -- "take the theme's style of their kind unless given one" --> mtheme
    text -- "takes the plain default text style without a Material theme" --> textstyle
    icon -- "takes the plain default icon style without a Material theme" --> iconstyle
    text -- "rejects a given style of another kind" --> textstyle
    coretext -- "asks a Material text for its style" --> text
    coretext -- "reads the colour and the family of a Material text style" --> textstyle

    classDef endpoint fill:none
    class bar,coretext,theme endpoint
```

#### An icon draws its glyph

An icon's paint, from its name to the glyph drawn in its box.

```mermaid
flowchart LR
    icon["material/<br>icon.py"]
    iconstyle["material/styles/<br>icon_style.py"]
    symbols[the symbols]
    font[the font path]
    coreicon[the core icon]
    theme[the core theme]
    base[the widget base]

    icon -- "follows a State given for its name" --> base
    icon -- "reads the family, the fonts and the colour of its style" --> iconstyle
    icon -- "looks up a symbol's glyph" --> symbols
    icon -- "loads the packaged icon fonts" --> symbols
    icon -- "has its glyph shaped in the icon font" --> font
    icon -- "resolves its colour in the theme above it" --> theme
    icon -- "draws the glyph centred in its box" --> coreicon

    classDef endpoint fill:none
    class symbols,font,coreicon,theme,base endpoint
```

#### A widget names a glyph

A glyph, from the widget that names it to the Material Symbols constant it
is named by.

```mermaid
flowchart LR
    fabmenu["material/<br>fab_menu.py"]
    menu["material/<br>menu.py"]
    buttons["material/<br>buttons.py"]
    textfields["material/<br>text_fields.py"]
    bar[the menu bar]
    comments[the comment overlay]
    symbols[the symbols]

    fabmenu & menu & bar & comments -- "name a glyph by its Material Symbols constant" --> symbols
    buttons & textfields -- "check whether a given icon is a Material Symbols constant" --> symbols

    classDef endpoint fill:none
    class bar,comments,symbols endpoint
```

#### A widget is built of Material parts

A Material widget built of other Material widgets, from the widget to the
parts it shows.

```mermaid
flowchart LR
    buttons["material/<br>buttons.py"]
    rail["material/<br>navigation_rail.py"]
    menu["material/<br>menu.py"]
    datepicker["material/<br>date_picker.py"]
    lists["material/<br>lists.py"]
    fabmenu["material/<br>fab_menu.py"]
    textfields["material/<br>text_fields.py"]
    dropdown["material/<br>dropdown_field.py"]
    selection["material/<br>selection_controls.py"]
    search["material/<br>search.py"]
    toolbar["material/<br>toolbar.py"]
    dialogs["material/<br>dialogs.py"]
    sheet["material/<br>sheet.py"]
    tooltip["material/<br>tooltip_widgets.py"]
    badge["material/<br>badge.py"]
    divider["material/<br>divider.py"]
    text["material/<br>text.py"]
    icon["material/<br>icon.py"]
    coretext[the core text]
    editable[the editable text]

    dialogs -- "shows its icon" --> icon
    dialogs & sheet & tooltip & badge -- "show their texts" --> text
    dialogs & sheet & tooltip & badge -- "set the type scale of a text" --> coretext
    sheet & tooltip & datepicker & lists & fabmenu & textfields & toolbar -- "show buttons among their parts" --> buttons
    search -- "builds its icons with the text field's icon builder" --> textfields
    dropdown -- "shows its choice in a text field that takes no typing" --> textfields
    dropdown -- "lists its options in a menu" --> menu
    menu -- "asks the width to take" --> dropdown
    textfields -- "asks which text to build and whether it looks focused" --> dropdown
    editable -- "asks for the nodes of a text that takes no typing" --> dropdown
    lists -- "shows a selection control in an item" --> selection
    rail -- "marks a destination with a badge" --> badge
    menu & datepicker & sheet -- "separate their parts with a divider" --> divider

    classDef endpoint fill:none
    class coretext,editable endpoint
```

#### A dropdown returns the focus to its field

A dropdown's menu, from the pick or the dismissal that closes it to the field
that takes the focus back.

```mermaid
flowchart LR
    menu["material/<br>menu.py"]
    dropdown["material/<br>dropdown_field.py"]
    window[the window]
    interaction[the core interaction]

    menu -- "reports a pick or a dismissal" --> dropdown
    dropdown -- "reads how the user last acted" --> window
    dropdown -- "focuses its field" --> interaction

    classDef endpoint fill:none
    class window,interaction endpoint
```

#### A widget arranges its parts with core pieces

A Material widget's parts, from the widget to the core pieces that pin,
collapse, scroll, move or hide them.

```mermaid
flowchart LR
    badge["material/<br>badge.py"]
    sheet["material/<br>sheet.py"]
    lists["material/<br>lists.py"]
    datepicker["material/<br>date_picker.py"]
    fabmenu["material/<br>fab_menu.py"]
    rail["material/<br>navigation_rail.py"]
    stick[the stick modifier]
    collapsible[the collapsible]
    scrolling[the scrolling]
    mods[the core modifiers]

    badge -- "makes the stick that pins it to a corner of a widget" --> stick
    sheet & lists -- "collapse a part in place" --> collapsible
    lists -- "scrolls a focused item into view" --> scrolling
    datepicker -- "scrolls its list of years" --> scrolling
    datepicker & fabmenu & lists & rail -- "wrap their parts in core modifiers" --> mods

    classDef endpoint fill:none
    class stick,collapsible,scrolling,mods endpoint
```

#### A date picker reads and names dates

A date, from the text a user types to the names a date picker shows.

```mermaid
flowchart LR
    datepicker["material/<br>date_picker.py"]
    textfields["material/<br>text_fields.py"]
    labels[the calendar labels]
    dateformat[the date format]

    datepicker -- "takes a typed date through a text field" --> textfields
    datepicker -- "formats and parses a typed date by its date format" --> dateformat
    datepicker -- "names its months and weekdays by its labels" --> labels

    classDef endpoint fill:none
    class labels,dateformat endpoint
```

#### A Material part is shown on the overlay

A dialog, a sheet, a snackbar or a loading indicator, from the call that
shows it to the entry the core overlay holds.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    dialogs["material/<br>dialogs.py"]
    buttons["material/<br>buttons.py"]
    snackbar["material/<br>snackbar.py"]
    loading["material/<br>loading_indicator.py"]
    sheet["material/<br>sheet.py"]
    overlay[the core overlay]

    code -- "shows a Material part through a shortcut" --> moverlay
    moverlay -- "builds the default content of a shortcut" --> dialogs & buttons & snackbar & loading
    moverlay -- "rounds a side sheet's inner corners by its style" --> sheet
    moverlay -- "shows each shortcut's content as an entry" --> overlay

    classDef endpoint fill:none
    class code,overlay endpoint
```

#### A reload carries a Material part

A modal entry shown from an intent, from its record to its replay after a
reload or a restart.

```mermaid
flowchart LR
    dev[the dev runner]
    moverlay[the Material overlay]
    overlay[the core overlay]

    moverlay -- "records a modal entry shown from an intent" --> overlay
    overlay -- "replays a record on the rebuilt overlay" --> moverlay
    dev -- "reads the records in the old process" --> overlay
    dev -- "replays a recorded entry in the new process" --> moverlay

    classDef endpoint fill:none
    class dev,overlay endpoint
```

#### A Material part closes its own entry

A sheet or a date picker on the overlay, from the handle it is given to
the result it closes with.

```mermaid
flowchart LR
    sheet["material/<br>sheet.py"]
    datepicker["material/<br>date_picker.py"]
    overlay[the core overlay]

    overlay -- "hands its handle to the content it shows" --> sheet & datepicker
    sheet & datepicker -- "close their own entry with a result" --> overlay

    classDef endpoint fill:none
    class overlay endpoint
```

#### A FAB menu staggers its reveal

A FAB menu opening, from its first item to its last, one timer each.

```mermaid
flowchart LR
    fabmenu["material/<br>fab_menu.py"]
    clock[the clock]

    fabmenu -- "staggers its items' reveal on timers" --> clock

    classDef endpoint fill:none
    class clock endpoint
```

#### A control shows an anchored popup

A popup, from the control that owns it to the overlay entry that holds it.

```mermaid
flowchart LR
    popupers[the popup controls]
    popup[the popup modifier]
    overlay[the core overlay]

    popupers -- "show a popup anchored to them" --> popup
    popup -- "shows the popup as an entry" --> overlay

    classDef endpoint fill:none
    class popup,overlay endpoint
```

#### A control describes itself

A control, from the semantics tree that asks about it to the entry it
answers with.

```mermaid
flowchart LR
    semtree[the semantics tree]
    described[the described controls]
    nodeowners[the node owners]
    slider["material/<br>slider.py"]
    inputs[the text inputs]
    editable[the editable text]

    semtree -- "asks a control what it says about itself" --> described & nodeowners & slider & inputs
    nodeowners & slider -- "answer through a node of their own" --> semtree
    inputs -- "hand over their editable text's node" --> editable

    classDef endpoint fill:none
    class semtree,editable endpoint
```

#### Assistive technology adjusts a slider

An adjustment from assistive technology, from the semantics tree to the
slider part it moves.

```mermaid
flowchart LR
    semtree[the semantics tree]
    slider["material/<br>slider.py"]

    semtree -- "adjusts a part for assistive technology" --> slider

    classDef endpoint fill:none
    class semtree endpoint
```

#### An indicator animates

A loading indicator or an indeterminate progress indicator, from its timer
to the value it paints.

```mermaid
flowchart LR
    loading["material/<br>loading_indicator.py"]
    progress["material/<br>progress_indicators.py"]
    clock[the clock]
    animatable[the animated value]
    kernel[the animation kernel]

    loading & progress -- "step their animation on a timer" --> clock
    loading & progress -- "run each step as an animated value" --> animatable
    progress -- "times each step on a linear motion" --> kernel

    classDef endpoint fill:none
    class clock,animatable,kernel endpoint
```

#### A loading indicator morphs its shapes

A loading indicator's shape, from the shapes its style names to the
outline it morphs to.

```mermaid
flowchart LR
    loading["material/<br>loading_indicator.py"]
    loadingstyle["material/styles/<br>loading_indicator_style.py"]
    shapes[the MD3 shapes]

    loading -- "takes the shapes and the motion of its style" --> loadingstyle
    loadingstyle -- "names the shapes a loading indicator morphs between" --> shapes
    loading -- "morphs between the MD3 shapes" --> shapes

    classDef endpoint fill:none
    class shapes endpoint
```

#### A surface's MD3 transition is chosen

A transition, from the code or the default that picks it to the kernel
definitions it is built from.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]
    kernel[the animation kernel]

    code -- "customises a transition" --> mtrans
    moverlay -- "takes the transition of each shortcut that has one" --> mtrans
    mnav -- "takes the page transition by default" --> mtrans
    mtrans -- "builds its definitions from the kernel's patterns" --> kernel

    classDef endpoint fill:none
    class code,kernel endpoint
```

#### A surface moves with an MD3 transition

A page, a dialog, a sheet or a snackbar in motion, from the core surface
that runs its phase to the frame the composer paints.

```mermaid
flowchart LR
    mtrans[the MD3 transitions]
    navigator[the core navigator]
    overlay[the core overlay]
    mtheme[the Material theme]

    overlay & navigator -- "read a phase's motion from the spec" --> mtrans
    overlay & navigator -- "have a frame painted" --> mtrans
    mtrans -- "names the scrim's colour by its role" --> mtheme

    classDef endpoint fill:none
    class navigator,overlay endpoint
```

#### An animation runs on an MD3 curve

A Material animation, from the widget that runs it to the curve it takes.

```mermaid
flowchart LR
    animated[the animated controls]
    search["material/<br>search.py"]
    mtrans[the MD3 transitions]
    curvestyles[the curve-naming styles]
    sheet["material/<br>sheet.py"]
    motion["material/<br>motion.py"]
    animatable[the animated value]
    kernel[the animation kernel]

    animated & search -- "run their states as animated values" --> animatable
    animated -- "time their states on the MD3 curves" --> motion
    mtrans -- "times its presets on the MD3 curves" --> motion
    curvestyles -- "name an MD3 curve for a motion of their widget" --> motion
    search -- "takes its focus margin's curve from its style module" --> curvestyles
    sheet -- "collapses a standard side sheet on an MD3 curve" --> motion
    motion -- "builds each curve as a kernel motion" --> kernel

    classDef endpoint fill:none
    class animatable,kernel endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/interactive_widget.py` | `InteractiveWidget`, the `Clickable` every Material control is built on, with the MD3 state layer, the focus ring and activation by Space and Enter |
| the text inputs | the controls whose input is an editable text, such as `material/search.py` and `material/text_fields.py` |
| the ring drawers | the controls that draw a focus ring of their own shape, such as `material/buttons.py` and `material/navigation_rail.py` |
| the layered controls | the controls whose state layer is as strong as their own state asks, such as `material/buttons.py`, `material/lists.py` and `material/menu.py` |
| the roving controls | the controls whose parts are one Tab stop, such as `material/button_group.py`, `material/lists.py` and `material/navigation_rail.py` |
| the press followers | the controls that follow the start and the end of a press, such as `material/button_group.py` and `material/lists.py` |
| `material/button_group.py` | the standard and the connected MD3 button groups |
| `material/chip.py` | `Chip`, the assist, filter, input and suggestion chips |
| `material/split_button.py` | `SplitButton`, an action button joined to a menu button |
| `material/menu.py` | `Menu`, the inline or popup menu, with its items and its submenus |
| `material/app.py` | `MaterialApp`, an app with the MD3 theme by default |
| `material/window.py` | `MaterialWindow`, a window with the Material overlay, navigator and background by default |
| `material/navigator.py` | `MaterialNavigator`, a navigator whose routes move with the MD3 page transition by default |
| the role-naming widgets | the widgets that name a colour by its role themselves, such as `material/button_group.py`, `material/buttons.py` and `material/date_picker.py` |
| the Material theme | the MD3 theme a seed colour builds, with what a widget takes from it: `material/theme/material_theme.py`, `material/theme/palette.py`, `material/theme/theme_data.py`, `material/theme/color_role.py`, `material/theme/form_factor.py` and `material/theme/elevation.py` (The Material Theme) |
| the Material styles | the style class of each Material widget, and the size tokens the button styles read: `material/styles/`, such as `material/styles/button_style.py` and `material/styles/card_style.py` |
| the slot-reading widgets | the widgets that read their style from the theme's slot themselves, such as `material/selection_controls.py` and `material/slider.py` |
| the class-themed widgets | the widgets other than the buttons and the toolbars that ask their style class for the theme's style, such as `material/button_group.py`, `material/card.py` and `material/chip.py` |
| the unthemed widgets | the widgets whose style is the caller's or their style class's default, such as `material/badge.py`, `material/date_picker.py` and `material/divider.py` |
| `material/toolbar.py` | `DockedToolbar` and the floating toolbars, a box of buttons that each take the style of its colour scheme |
| the sized controls | the controls whose height or touch target follows the form factor, such as `material/buttons.py`, `material/chip.py` and `material/menu.py` |
| the raised surfaces | the widgets whose container stands at an elevation, such as `material/buttons.py`, `material/card.py` and `material/date_picker.py` |
| the colour resolvers | the widgets that resolve a colour of their style themselves, such as `material/buttons.py`, `material/date_picker.py` and `material/divider.py` |
| the density-checked styles | the styles with a density step of their own, such as `material/styles/menu_style.py` and `material/styles/search_bar_style.py` |
| `material/text.py` | `Text`, a `TextBase` drawn in the Material theme's text style unless given one |
| `material/icon.py` | `Icon`, an `IconBase` that draws a Material Symbols glyph in the Material theme's icon style unless given one |
| `material/styles/text_style.py` | `TextStyle`, the colour and the font family of a Material text |
| `material/styles/icon_style.py` | `IconStyle`, the family, the colour and the fonts of a Material icon |
| the recolouring controls | the controls that recolour their texts and icons with their state, such as `material/buttons.py`, `material/button_group.py` and `material/lists.py` |
| the labelled controls | the controls that give their labels a type scale and never replace a text's or an icon's style, such as `material/chip.py` and `material/date_picker.py` |
| `material/buttons.py` | `Button`, `IconButton`, `ToggleButton` and `Fab`, the MD3 buttons |
| `material/navigation_rail.py` | `NavigationRail`, the MD3 rail of destinations |
| `material/date_picker.py` | the MD3 date pickers, docked and modal, and the date input |
| `material/lists.py` | the MD3 list items, plain, selectable and expandable |
| `material/fab_menu.py` | `FabMenu`, the FAB that opens a list of actions |
| `material/text_fields.py` | `TextField`, the filled or outlined MD3 text field |
| `material/dropdown_field.py` | `DropdownField`, the MD3 exposed dropdown menu: a text field that picks one value from a menu |
| `material/selection_controls.py` | `Checkbox`, `RadioButton` and `Switch` |
| `material/dialogs.py` | `BasicDialog`, the MD3 basic dialog, with its icon, its title, its text and its actions |
| `material/sheet.py` | `SideSheet` and `BottomSheet`, the sheets shown on the overlay; `StandardSideSheet`, a side sheet that collapses in place |
| `material/tooltip_widgets.py` | `Tooltip` and `RichTooltip`, the MD3 content a tooltip shows |
| `material/badge.py` | `SmallBadge` and `LargeBadge`, a dot or a count pinned to a corner of the widget it marks |
| `material/snackbar.py` | `Snackbar`, a short message on a box |
| `material/divider.py` | `HorizontalDivider` and `VerticalDivider`, a line between parts |
| `material/loading_indicator.py` | `LoadingIndicator`, the MD3 shape that morphs while work goes on |
| `material/progress_indicators.py` | the linear and circular progress indicators, each determinate or indeterminate |
| the Material overlay | the MD3 shortcuts on the overlay, the intents they resolve and the surface a ViewModel is typed against: `material/overlay.py`, `material/intents.py` and `material/protocols.py` (The Material Overlay) |
| the popup controls | the controls that show a popup anchored to them, such as `material/date_picker.py` and `material/fab_menu.py` |
| the described controls | the controls that say what they are through the node their base makes, such as `material/buttons.py`, `material/button_group.py` and `material/chip.py` |
| the node owners | the controls that make the node they answer the semantics tree through, such as `material/lists.py` and `material/menu.py` |
| `material/slider.py` | the horizontal and vertical sliders, plain, centred or ranged, whose thumbs assistive technology adjusts one by one |
| the MD3 transitions | the specs a surface moves with, and the composers that paint a frame of one: `material/transition_spec.py`, `material/transitions.py`, `material/transition_visual_spec.py`, `material/navigation_visual_state.py` and `material/overlay_visual_state.py` (The MD3 Transitions) |
| the animated controls | the controls that time their state changes on the MD3 curves, such as `material/buttons.py`, `material/button_group.py` and `material/date_picker.py` |
| `material/search.py` | `SearchBar` and `DockedSearchBar`, whose focus margin moves on the curve its style module names |
| the curve-naming styles | the styles that name the MD3 curve of a motion, such as `material/styles/button_group_style.py` and `material/styles/loading_indicator_style.py` |
| `material/motion.py` | the MD3 motion scheme, a curve per speed for movement and for effects |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the core interaction | the host every control inherits, with the nodes and the scopes it takes its input through: `widgets/clickable.py` and `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the core theme | the theme above a widget, the colour token, the resolution of a colour and the generation a kept colour is checked against: `theme/theme.py`, `theme/types.py`, `theme/resolver.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| the core app | the app a Material app is built on, the holder of the theme: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the test harness | the app a test mounts its widget in: `testing/harness.py` ([TESTING.md](TESTING.md)) |
| the reload error card | the card a failed reload shows: `dev/error_overlay.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the core toggle | the clickable that flips a value and says it is checked: `widgets/toggleable.py` |
| the paint reach | what a widget draws past its rect, told to the containers above: `widgeting/paint_reach.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the scrolling | the viewport, the scrollable and the controller a part scrolls in: `layout/scroll_viewport.py`, `layout/scrollable.py` and `scrolling/controller.py` ([LAYOUT.md](LAYOUT.md)) |
| the core modifiers | the move, the fade, the hiding and the pass-through a part is wrapped in: `modifiers/transform.py`, `modifiers/visible.py`, `modifiers/block_focus_traversal.py` and `modifiers/passthrough_pointer.py` ([MODIFIER.md](MODIFIER.md), [HIT_TESTING.md](HIT_TESTING.md)) |
| the menu bar | the in-app bar that shows a menu under each title: `menubar/bar.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the window | the core window, the holder of its root, its overlay and its focus: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the core overlay | the entries a window shows above its content, each anchored, timed and composed: `overlay/overlay.py`, `overlay/overlay_position.py`, `overlay/layer_composer.py`, `overlay/overlay_handle.py` and `overlay/overlay_aware.py` ([OVERLAY.md](OVERLAY.md)) |
| the core navigator | the routes of a window and the motion between them: `navigation/navigator.py` and `navigation/layer_composer.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the animation kernel | the definitions, the patterns and the motions a transition is built from: `animation/transition_definition.py`, `animation/transition_pattern.py` and `animation/motion.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the colour library | the MD3 dynamic colour algorithm: `materialyoucolor` |
| the generic palettes | the palette extension of each widget that belongs to no design system, such as `scrolling/scrollbar_theme_data.py` and `menubar/theme_data.py` ([THEME.md](THEME.md)) |
| `rendering/shadow.py` | `Shadow`, one shadow layer in CSS `box-shadow` terms ([BOX.md](BOX.md)) |
| the box | the box that draws a widget's container, border and shadows, and the modifier that gives a widget's box its layers: `widgets/box.py` and `modifiers/shadow.py` ([BOX.md](BOX.md), [MODIFIER.md](MODIFIER.md)) |
| the tooltip modifier | the box a tooltip wraps its widget in: `modifiers/tooltip.py` ([MODIFIER.md](MODIFIER.md)) |
| the stick modifier | the placement of a widget at a point of another: `modifiers/stick.py` ([MODIFIER.md](MODIFIER.md)) |
| the collapsible | the container that opens and closes its child along one axis: `layout/collapsible.py` |
| the dev runner | the restart of an app under hot reload: `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the popup modifier | the transient entry anchored to a widget: `modifiers/popup.py` ([MODIFIER.md](MODIFIER.md)) |
| the semantics tree | what assistive technology is told about each widget, and the node a widget answers through: `runtime/semantics_tree.py` and `widgets/semantics.py` ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the editable text | the text a field edits, with the semantics node of the field: `widgets/editable_text.py` ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the animated value | a value that moves to its target on a motion: `animation/animatable.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the MD3 shapes | the MD3 shape outlines a loading indicator morphs between: `material/shapes.py` |
| `material/styles/loading_indicator_style.py` | `LoadingIndicatorStyle`, the colours, the size, the shapes and the motion of a loading indicator |
| the comment overlay | the marks a comment in the running app is drawn with: `dev/comment_overlay.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the calendar labels | the month and weekday names a date picker shows: `material/calendar_labels.py` |
| the date format | the pattern a typed date is formatted and parsed by: `material/date_format.py` |
| the core text | the text widget a Material text is built on, the style it reads and the type scale a label's role comes from: `widgets/text.py`, `widgets/text_style.py` and `theme/type_scale.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the core icon | the icon widget a Material icon is built on, which centres a shaped glyph in its box: `widgets/icon.py` |
| the font path | the typeface of a family, and a glyph shaped in it: `rendering/skia/font.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the symbols | the Material Symbols names and glyphs, and the icon fonts packaged beside them: `material/symbols/` |
| the widget base | the `State` a widget follows while mounted: `widgeting/widget_binding.py`, `widgeting/widget_lifecycle.py` and `widgeting/held_subscription.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- Every style in `material/styles/` is an instance of a frozen dataclass.
- No module of `material/styles/` reads the form factor.
- `Icon._style` is written by `Icon.__init__` and by the recolouring
  controls.
- `Menu._width_source`, `Menu._open_item` and `MenuItem._set_selected` are
  called or written from outside `material/menu.py` by
  `material/dropdown_field.py` only.

## The Material Theme

The Material theme holds what a Material widget takes from the app's theme:
its colours, its size, its shadows and its default style.

### Structure

#### A theme is built from a seed

A theme, from the seed colour and the form factor the code picks to the
extensions the core theme holds.

```mermaid
flowchart LR
    code[the app's code]
    mapp[the Material app]
    factory["material/theme/<br>material_theme.py"]
    palette["material/theme/<br>palette.py"]
    formf["material/theme/<br>form_factor.py"]
    data["material/theme/<br>theme_data.py"]
    role["material/theme/<br>color_role.py"]
    schemes[the scheme variants]
    colourutils[the colour utilities]
    colorlib[the colour library]
    generic[the generic palettes]
    theme[the core theme]

    code & mapp -- "build a theme from a seed colour" --> factory
    code & factory & palette -- "name a scheme variant" --> schemes
    palette -- "normalises the seed colour" --> colourutils
    palette -- "keys each colour by its role" --> role
    code -- "picks a built-in form factor or changes one step" --> formf
    factory -- "derives the colour roles of one scheme" --> palette
    palette -- "solves the scheme of the seed" --> colorlib
    factory -- "resolves the form factor it is given" --> formf
    factory -- "puts the roles and the form factor in the Material extension" --> data
    factory -- "names each generic palette colour by its role" --> role
    data -- "falls back to the default form factor" --> formf
    factory -- "fills each generic widget's palette with roles" --> generic
    factory -- "returns a theme holding the extensions" --> theme

    classDef endpoint fill:none
    class code,mapp,schemes,colourutils,colorlib,generic,theme endpoint
```

#### A colour role is resolved

A colour role, from the code that names it to the colour the Material
extension holds for it.

```mermaid
flowchart LR
    users[the role users]
    theme[the core theme]
    role["material/theme/<br>color_role.py"]
    data["material/theme/<br>theme_data.py"]

    users -- "name a colour by its role" --> role
    users -- "resolve a colour in the theme above them" --> theme
    theme -- "asks a role for its colour in the theme" --> role
    role -- "looks up the Material extension" --> theme
    role -- "reads its colour from the Material extension" --> data

    classDef endpoint fill:none
    class users,theme endpoint
```

#### A control is sized by the form factor

A control's size, from its measure to the form factor of the theme above
it.

```mermaid
flowchart LR
    sized[the sized controls]
    styles[the Material styles]
    formf["material/theme/<br>form_factor.py"]
    data["material/theme/<br>theme_data.py"]
    theme[the core theme]

    sized -- "ask for the form factor and the touch target where they measure" --> formf
    styles -- "check a density step" --> formf
    formf -- "reads the theme above the control" --> theme
    formf -- "reads the form factor of the Material extension" --> data

    classDef endpoint fill:none
    class sized,styles,theme endpoint
```

#### A surface is raised to an elevation

An elevation level, from the widget that has one to the shadow layers its
box draws.

```mermaid
flowchart LR
    code[the app's code]
    raised[the raised surfaces]
    elevation["material/theme/<br>elevation.py"]
    role["material/theme/<br>color_role.py"]
    shadow["rendering/<br>shadow.py"]
    box[the box]

    code & raised -- "turn an elevation level into shadow layers" --> elevation
    elevation -- "builds the layers of each level" --> shadow
    elevation -- "colours the layers by the shadow role" --> role
    code & raised -- "give the layers to a box" --> box

    classDef endpoint fill:none
    class code,raised,shadow,box endpoint
```

#### A widget takes its default style

A widget's default style, from the read of its slot to the default an
empty slot builds.

```mermaid
flowchart LR
    styles[the Material styles]
    readers[the slot readers]
    data["material/theme/<br>theme_data.py"]

    styles & readers -- "read the style of their kind" --> data
    data -- "builds the default style of an empty slot once, for every theme" --> styles

    classDef endpoint fill:none
    class styles,readers endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/theme/material_theme.py` | `MaterialThemeFactory`, which builds a Material theme from a seed colour, a scheme variant, a contrast level and a form factor |
| `material/theme/palette.py` | `from_seed`, the colour of every MD3 role in one scheme of a seed colour |
| `material/theme/form_factor.py` | `FormFactor`, the component sizes of one kind of device, with the reads of it a control makes where it measures |
| `material/theme/theme_data.py` | `MaterialThemeData`, the Material extension of a theme: the colour roles, the form factor and a style slot per widget variant |
| `material/theme/color_role.py` | `ColorRole`, the MD3 colour roles, each a colour token a theme resolves |
| `material/theme/elevation.py` | `elevation_shadows`, the MD3 shadow layers of each elevation level |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the Material app | the app that builds the default theme: `material/app.py` (Overview) |
| the scheme variants | the algorithms a scheme is derived from a seed by, and the default contrast: `material/theme/scheme_variant.py` |
| the colour utilities | the parsing of a literal colour: `colors/utils.py` |
| the colour library | the MD3 dynamic colour algorithm: `materialyoucolor` |
| the generic palettes | the palette extension of each widget that belongs to no design system, such as `scrolling/scrollbar_theme_data.py` and `menubar/theme_data.py` ([THEME.md](THEME.md)) |
| the core theme | the container of the extensions, the colour token and its resolution, and the theme above a widget: `theme/theme.py`, `theme/types.py` and `theme/resolver.py` ([THEME.md](THEME.md)) |
| the role users | the code that names a colour by its role, such as the Material styles, `material/interactive_widget.py` and `material/window.py` (Overview) |
| the sized controls | the controls whose height or touch target follows the form factor, such as `material/buttons.py`, `material/chip.py` and `material/menu.py` (Overview) |
| the Material styles | the style class of each Material widget, and the size tokens the button styles read: `material/styles/`, such as `material/styles/button_style.py` and `material/styles/card_style.py` (Overview) |
| the raised surfaces | the widgets whose container stands at an elevation, such as `material/buttons.py`, `material/card.py` and `material/date_picker.py` (Overview) |
| `rendering/shadow.py` | `Shadow`, one shadow layer in CSS `box-shadow` terms ([BOX.md](BOX.md)) |
| the box | the box that draws a widget's container, border and shadows, and the modifier that gives a widget's box its layers: `widgets/box.py` and `modifiers/shadow.py` ([BOX.md](BOX.md), [MODIFIER.md](MODIFIER.md)) |
| the slot readers | the Material widgets that read their slot themselves, such as `material/text.py`, `material/icon.py` and `material/selection_controls.py` (Overview) |

### Rules

- `material/theme/` imports a module of `material/styles/` only under
  `TYPE_CHECKING` or inside a function.

## The Material Overlay

The Material overlay shows the MD3 dialog, sheets, snackbar and loading
indicator, one call each. A ViewModel shows a dialog, a sheet or a loading
indicator from an intent, with no widget in hand.

### Structure

#### An intent is turned into a widget

An intent a dialog or a loading indicator is named by, from the code that
names it to the widget the overlay shows for it.

```mermaid
flowchart LR
    code[the app's code]
    moverlay["material/<br>overlay.py"]
    mintents["material/<br>intents.py"]
    core[the core overlay]

    code -- "names a dialog or a loading indicator" --> mintents
    code -- "adds its own intents through a factory" --> moverlay
    moverlay -- "maps the default intents to their widgets" --> mintents
    moverlay -- "turns an intent into its widget" --> core

    classDef endpoint fill:none
    class code,core endpoint
```

#### A shortcut shows an entry

A dialog, a sheet, a snackbar or a loading indicator, from the call to the
entry the core overlay shows, until the entry closes.

```mermaid
flowchart LR
    code[the app's code]
    moverlay["material/<br>overlay.py"]
    components[the Material components]
    transitions[the MD3 transitions]
    styles[the Material styles]
    cornermod[the corner modifier]
    core[the core overlay]

    code -- "shows a Material part through a shortcut" --> moverlay
    moverlay -- "builds the default dialog, snackbar and indicator" --> components
    moverlay -- "checks a sheet's kind" --> components
    moverlay -- "gives the default dialog's button its style" --> styles
    moverlay -- "rounds a side sheet's inner corners" --> cornermod
    moverlay -- "takes the transition of a dialog, a sheet and a snackbar" --> transitions
    moverlay -- "shows each shortcut's content with its transition and position" --> core
    moverlay -- "closes the loading indicator as its block ends" --> core

    classDef endpoint fill:none
    class code,components,transitions,styles,cornermod,core endpoint
```

#### A window gets its overlay

A window's overlay, from its default factory to the composer that paints
its layers.

```mermaid
flowchart LR
    mwindow[the Material window]
    moverlay["material/<br>overlay.py"]
    mcomposer[the Material composer]
    core[the core overlay]

    mwindow -- "makes a Material overlay by default" --> moverlay
    moverlay -- "makes its composer" --> mcomposer
    moverlay -- "gives the core overlay its composer" --> core
    core -- "has each layer's content and scrim painted" --> mcomposer

    classDef endpoint fill:none
    class mwindow,mcomposer,core endpoint
```

#### A ViewModel reaches the overlay

A ViewModel's overlay, from its type to the window's overlay it reaches.

```mermaid
flowchart LR
    code[the app's code]
    mprotocols["material/<br>protocols.py"]
    moverlay["material/<br>overlay.py"]
    core[the core overlay]

    code -- "types the overlay a ViewModel takes" --> mprotocols
    code -- "keeps a stand-in made from a widget" --> moverlay
    mprotocols -- "types the loading block" --> moverlay
    moverlay -- "resolves the overlay of each call through the core stand-in" --> core

    classDef endpoint fill:none
    class code,core endpoint
```

#### A reload carries an entry

A modal entry shown from an intent, from its record to its replay after a
reload or a restart.

```mermaid
flowchart LR
    dev[the dev runner]
    moverlay["material/<br>overlay.py"]
    core[the core overlay]

    moverlay -- "records a modal entry shown from an intent, with its replay" --> core
    core -- "replays a record on the rebuilt overlay" --> moverlay
    dev -- "reads the records in the old process" --> core
    dev -- "replays a recorded entry in the new process" --> moverlay
    moverlay -- "resolves an intent made before the reload" --> core

    classDef endpoint fill:none
    class dev,core endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/overlay.py` | `MaterialOverlay`, an `Overlay` subclass with the MD3 shortcuts and the Material composer; `MaterialOverlayProxy`, its stand-in, an `OverlayProxy`; `WhileLoading`, a loading indicator held for a block |
| `material/intents.py` | `BasicDialogIntent` and `LoadingIntent`, the intents every `MaterialOverlay` resolves by default |
| `material/protocols.py` | `MaterialOverlayProtocol`, the `OverlayProtocol` extended with the shortcuts, which a ViewModel is typed against |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the core overlay | the entries, their handles, their positions, the intent table and the stand-in base: `overlay/overlay.py`, `overlay/overlay_handle.py`, `overlay/overlay_position.py`, `overlay/intent_resolver.py` and `overlay/proxy.py` ([OVERLAY.md](OVERLAY.md)) |
| the Material components | the widgets a shortcut builds or checks for: `material/dialogs.py`, `material/sheet.py`, `material/snackbar.py`, `material/loading_indicator.py` and `material/buttons.py` (Overview) |
| the MD3 transitions | the transition a dialog, a sheet and a snackbar run: `material/transition_spec.py` (The MD3 Transitions) |
| the Material composer | the content moving with the transition, and the scrim: `material/overlay_visual_state.py` (The MD3 Transitions) |
| the Material styles | the style of the default dialog's button: `material/styles/button_style.py` (Overview) |
| the corner modifier | the rounded corners a side sheet is clipped to: `modifiers/corner_radius.py` ([MODIFIER.md](MODIFIER.md)) |
| the Material window | the window that makes a Material overlay by default: `material/window.py` (Overview) |
| the dev runner | the restart of an app under hot reload: `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Rules

- `material/overlay.py` imports `material/protocols.py` only under
  `TYPE_CHECKING`.
- Each shortcut of `MaterialOverlay` is declared on
  `MaterialOverlayProtocol`. `MaterialOverlayProxy` forwards each of them.

## The MD3 Transitions

The MD3 transitions move a page, a dialog, a sheet or a snackbar in and out
the way MD3 asks. An app changes one by customising its preset.

### Structure

#### A transition is chosen

A transition, from the code that picks or customises it to the definitions
it is built from.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    mnav[the Material navigator]
    spec["material/<br>transition_spec.py"]
    factories["material/<br>transitions.py"]
    motion[the MD3 motion]
    kernel[the animation kernel]

    code -- "customises a preset's enter and exit" --> spec
    code -- "builds a fade, a scale or a slide" --> factories
    moverlay -- "takes each shortcut's preset" --> spec
    mnav -- "takes the page preset by default" --> spec
    spec -- "times each definition on an MD3 curve" --> motion
    spec -- "builds each definition from the kernel's patterns" --> kernel
    factories -- "builds each definition from a pattern and a curve of the kernel" --> kernel

    classDef endpoint fill:none
    class code,moverlay,mnav,motion,kernel endpoint
```

#### A surface gets its composer

The Material composers, from the defaults that make them to the overlay
and the navigator that paint with them.

```mermaid
flowchart LR
    mdefaults[the Material defaults]
    navstate["material/<br>navigation_visual_state.py"]
    overlaystate["material/<br>overlay_visual_state.py"]

    mdefaults -- "make the composer of the overlay and of the navigator" --> overlaystate & navstate

    classDef endpoint fill:none
    class mdefaults endpoint
```

#### A frame is painted

One frame of a page's or a layer's transition, as the core surface that
runs it has it painted.

```mermaid
flowchart LR
    navigator[the core navigator]
    overlay[the core overlay]
    navstate["material/<br>navigation_visual_state.py"]
    overlaystate["material/<br>overlay_visual_state.py"]
    visual["material/<br>transition_visual_spec.py"]
    spec["material/<br>transition_spec.py"]
    tstate[the transition state]
    modifiers[the modifiers]
    canvas[the canvas]
    mtheme[the Material theme]
    observable[the derived States]
    kernel[the animation kernel]

    overlay & navigator -- "read a phase's motion from the spec" --> spec
    navigator -- "has the pages of a push or a pop painted" --> navstate
    overlay -- "has each layer composed" --> overlaystate
    overlaystate -- "follows the layer's phase and progress" --> tstate
    navstate & overlaystate -- "resolve the look of a frame" --> visual
    visual -- "picks the definition of the phase and the direction" --> spec
    visual -- "resolves the frame's values from the definition's pattern" --> kernel
    navstate -- "paints each page faded, scaled and moved" --> canvas
    overlaystate -- "wraps the content and the scrim in their frame's modifiers" --> modifiers
    overlaystate -- "names the scrim's colour by its role" --> mtheme
    overlaystate -- "derives each frame's values from the layer's phase" --> observable
    overlaystate -- "has the content positioned" --> overlay

    classDef endpoint fill:none
    class navigator,overlay,tstate,modifiers,canvas,mtheme,observable,kernel endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/transition_spec.py` | `MaterialTransitionSpec`, an enter and an exit definition, their backward variants and the scrim's mode; `MaterialTransitions`, the MD3 preset of each surface |
| `material/transitions.py` | the factories of the fade, scale and slide definitions an app customises a preset with, on the MD3 durations |
| `material/transition_visual_spec.py` | `resolve_material_transition_visual_spec`, the look of one frame of a spec: the content's opacity, scale and translation, and the scrim's opacity |
| `material/navigation_visual_state.py` | `MaterialNavigationLayerComposer`, which paints the two pages of a push or a pop |
| `material/overlay_visual_state.py` | `MaterialOverlayLayerComposer`, which wraps a layer's content and scrim in the modifiers of each frame |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the Material overlay | the overlay whose dialog, sheets and snackbar each run a preset: `material/overlay.py` (The Material Overlay) |
| the Material navigator | the navigator whose routes run the page preset by default: `material/navigator.py` (Overview) |
| the MD3 motion | the curves a preset is timed on: `material/motion.py` (Overview) |
| the Material defaults | the window, the overlay and the navigator, which make the Material composers: `material/window.py`, `material/overlay.py` and `material/navigator.py` (Overview, The Material Overlay) |
| the animation kernel | the definitions, the patterns and the motions a transition is built from: `animation/transition_definition.py`, `animation/transition_pattern.py` and `animation/motion.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the core navigator | the routes of a window and the push and pop between them: `navigation/navigator.py` and `navigation/layer_composer.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the core overlay | the entries a window shows above its content, each with its layer: `overlay/overlay.py` and `overlay/layer_composer.py` ([OVERLAY.md](OVERLAY.md)) |
| the transition state | the phase and the progress of a layer's transition: `transition/state.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the modifiers | the opacity, scale, translation and background a layer is wrapped in: `modifiers/transform.py` and `modifiers/background.py` ([MODIFIER.md](MODIFIER.md)) |
| the canvas | the opacity layer a fading page is painted on, and the reach that bounds it: `rendering/skia/color.py` and `widgeting/paint_reach.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the Material theme | the colour roles a scrim is named by: `material/theme/color_role.py` (The Material Theme) |
| the derived States | the States a composer derives from the phase of a layer: `observable/combine.py` and `observable/computed.py` ([OBSERVABLE.md](OBSERVABLE.md)) |

### Rules

- `MaterialNavigationVisualMapper` and `MaterialOverlayVisualMapper` take a
  frame's opacity, scale and translation from
  `resolve_material_transition_visual_spec`. `MaterialOverlayVisualMapper`
  takes the scrim's opacity from it too.
