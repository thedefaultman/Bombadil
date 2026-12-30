# Browser hands

> **Status:** Partly shipped: the hands, the takeover, the guard and the row above the pill are built and tested in a real headless Chromium, and were tried on 2026-12-25 on a Hyprland desktop in an emulated virtual machine. Uploading and pasting files, the card for shared documents and a few smaller things are designed. Real hardware, live sites and a turn with a live model are still untried ([what is built](#what-is-built))  
> **Code:** `src/bombadil/browserd/tools.py`, `src/bombadil/browserd/hands.py`, `src/bombadil/browserd/handtab.py`, `src/bombadil/browserd/handpage.py`, `src/bombadil/browserd/look.py`, `src/bombadil/browserd/leaving.py`, `src/bombadil/browserd/service.py`, `src/bombadil/browserd/client.py`, `src/bombadil/browserd/cdp.py`, `share/bombadil/leaving.toml`, `shell/WheelRow.qml`, `shell/PillState.qml`, `shell/shell.qml`, `src/bombadil/agentd.py`, `src/bombadil/mcp_server.py`, `src/bombadil/narrate.py`, `src/bombadil/launcher.py`, `src/bombadil/providers.py`, `src/bombadil/paths.py`  
> **Design:** [the passenger brief](../design/passenger-brief.md#3-the-machines-hands-in-the-browser-and-taking-the-wheel), piece 3; [the everyday work brief](../design/everyday-work-brief.md#the-rules), rules 2, 3 and 5, [the hand-over](../design/everyday-work-brief.md#the-hand-over-one-look-one-wording) and item 4 of [what comes after](../design/everyday-work-brief.md#after-these-in-order). The contract the code comments point to is [CONNECT.md](../CONNECT.md#the-browser-hands)  
> **Verified:** 2026-12-25 against the branch that adds it, at `9635d26`, after a second round of fixes, with `main` merged in. Read in full: `tools.py`, `hands.py` and `leaving.py`. Of the other modules of the hands, of `agentd.py` and of the bar, what the second round changed was read again, and the rest was read in full at `44f103f`. Of `leaving.toml` the head, the English words, the sums, the boxes and the lists after them were read, not every site and not every word of the other languages. What the last fixes changed was read at `ac63adb`, whose line numbers these are. Counted by running: the rows of the table, and the tests of each file, by collecting them. The tests were run by the people who built the parts and not again for this page, and the times under [How a takeover is told](#how-a-takeover-is-told) that say "measured" are theirs. On 2026-12-25 what this page says of turns that run beside each other was checked against the working tree: the broker in `tools.py` and the calls into it from `agentd.py` were read, and the two limits about a second task under [Known gaps](#known-gaps) were reproduced with the broker alone. On 2026-12-26 the tests of turns that run beside each other in `tests/test_browser_tools.py` and `tests/test_agentd_tasks.py`, against the stub service, were added and run; none runs a real browser

The machine can use a web page for the person: it opens a page in the browser panel, reads it, clicks, types, scrolls and picks from lists, while the person watches an orange frame round the page and an orange pointer that glides to each thing before it is pressed. Moving the mouse takes the browser over, and saying "continue" gives it back. At a button that reaches another person or cannot be taken back (Send, Post, Pay, Submit, Accept), and at a sign-in, a code or a puzzle, the machine stops and it is the person's press. When Bombadil is [setting a connection up](#setting-up) it waits for the sign-in and goes on by itself.

It exists because the web is where the machine acts in the person's own accounts, so it is what most needs to be seen and what undo can least follow. That gives the three ideas the code is built on: nothing happens in a page that is not shown, the person's hand always wins, and the last step toward other people is never the machine's.

![A page called Access tokens in the browser panel, with a thin orange frame round it. The name "release notes" has been typed. An orange pointer stands on a blue button with a ring round it, and a small label beside it says "Click: Generate token". The line above the pill says "Clicking “Generate token” on example.com", cut at its end.](../screens/browser-hands/working.png)

## What is built

| Part | Status |
|---|---|
| Nine tools for the agent: open, look, click, type, press a key, scroll, read, hand over, wait for a sign-in | Built, tested in a real headless Chromium |
| [Setting a connection up](#setting-up): the presses a setup needs, the wait for the person's sign-in, the keys taken into the connection | Built, tested with imitation pages in a real headless Chromium. No live site |
| The orange frame, the gliding pointer with its ring and label, the line above the pill that says each step | Built |
| Taking over by mouse, key, touch or wheel, by going to another page, and by putting the panel away; the row with Continue and Done, whose words bring the panel back | Built. The mouse was tried with real pointer input on Hyprland and on another compositor (sway). Touch is untried |
| The guard: which buttons and boxes are the person's, as a table a person can add a site to | Built. The names of buttons are not yet checked on the live sites |
| Rule 5: after reading other people's words, only known addresses | Built, for the address the hands open. Typing is not held to it, [on purpose](#where-the-hands-may-go) |
| No hands in a routine's turn, nor in what goes with an unattended update, since nobody watches them | Built |
| Choosing a file in a page, dropping or pasting one, uploading a download again | Designed. A file box is the person's (`file`) |
| The card that shows what changes in a shared document and who can see it, before it goes in | Designed. Typing in a shared document is the person's (`shared`) |
| The card for a Teams message whose own Send releases it | Designed |
| Playing back the steps of a browser turn ("Watch again") | Designed |
| A real Hyprland desktop with the real panel | Tried on 2026-12-25 in an emulated virtual machine: Hyprland 0.57.2, a visible Chromium 159, pointer and keys through libinput, and a stand-in for the model. The takeover, Continue, Done, the stop at Send, the hand-over of a sign-in and reduced motion worked |
| Real hardware, live sites, a turn with a live Claude or Codex, a touchscreen, several monitors | Not yet tried |

## How it works

### What the person sees

| Moment | What is on the screen |
|---|---|
| The machine starts on a page | The browser panel slides in. A 3 px orange frame lies round the page, and it does not move or pulse. The line above the pill says "Opening example.com" |
| It reads the page | "Looking at example.com" or "Reading example.com". Nothing moves in the page |
| It clicks | The pointer glides to the button in 0.35 s, a ring goes round the button, the label says "Click: Generate token", and 0.18 s later it presses. The line says "Clicking “Generate token” on example.com". The label stays for 1.4 s |
| It types | The label says "Type: Search" and the line "Filling “Search” on example.com". The text appears piece by piece, at most about two seconds for the longest. In a password box the page itself shows dots |
| It picks from a list, or sets a date or a slider | The label says "Choose:" with the choice, or "Set:" with the name of the box |
| It comes to a button that reaches people | The pointer glides to it and stays there, labelled "Yours: Send". The row above the pill says "Yours: Send", and the line says "That button is yours to press". The machine does what else is left on that page, without leaving it, and ends its turn with a line that says it is ready |
| The button has no name to read | The same, with "Yours: this button". The closing line says where it is: "Press the button under my pointer, then say continue." |
| They press the row's words, "You have the browser" or "Yours: Send" | The browser panel comes to the front, from behind Details or another panel, and the pill gives the keyboard back first, so that a password typed next goes to the page. Nothing else changes: who has the browser stays as it is |
| They ask "what are you holding?", or click the dot at rest, while the browser is theirs or a button waits | [The holding card](memory.md) lists it under "Waiting for you", with the site. A press on it shows the browser and puts the card away |
| The card with the recovery key has not been answered yet | It waits until the row is gone, because it would lie over the page ([recovery](recovery.md#the-recovery-key)) |
| What it is to press lies at the foot of the page, where the pill is | The page scrolls up by as much as it takes, so that the person sees the button and its label. What cannot be scrolled is pressed where it is |
| The person moves the mouse over the page, clicks, types, scrolls or touches it, or goes to another page | The frame fades out in 0.25 s, the pointer goes (only one that waits on a button stays), and the machine stops in the middle of what it did. The row says "You have the browser" with **Continue** and **Done**, and the line says it once. The turn finishes whatever else it was doing and ends with one line that says what is left, such as "Say continue when I should go on." |
| A sign-in, a code sent to a phone or a picture puzzle | The same row, without the mouse having moved, and the pill says "Waiting for you to sign in". The agent holds `browser_wait` and takes the browser back by itself once the page stops asking. A turn that does not wait ends with what is left: "Sign in, then say continue." |
| A card number, a file to choose, a question the page asks in a box of its own | The same row, without the mouse having moved. The closing line says what is left, and the browser stays theirs |
| The person says "continue", or presses Continue | An ordinary turn starts (with other tasks running it may wait for one of them first, see [known limits](#known-gaps)). The row goes, the machine looks at the page first, and it knows which pages the person went to, which buttons they pressed, and whether a click of its own had already gone out when they took the page |
| The person presses Done, or says "stop" with nothing running | The row goes. A typed "stop" is answered "Nothing is running. The browser is yours." The page stays as it is |
| They leave the row for half an hour | It goes by itself, and their next ask is told what happened on the page |

![The page of access tokens after the person moved the mouse over it. The orange frame, the ring and the machine's pointer are gone, and only the ordinary mouse pointer is there. Above the pill a line says "The name is in. Say continue to go on.", and under it stands the row "You have the browser" with the buttons Continue and Done.](../screens/browser-hands/taken.png)

![A page called New message whose subject and text the machine has filled in. The orange frame is still round the page, the orange pointer rests on the Send button with a ring round it, and the label beside it says "Yours: Send". Above the pill a line says "Written. Send is yours to press.", and under it stands the row "Yours: Send" with Continue and Done.](../screens/browser-hands/yours.png)

Under reduced motion (`BOMBADIL_REDUCE_MOTION=1`, or the browser's own setting) nothing glides or fades: the pointer is at the button at once. With the first it also rests there 0.4 s before the press, so that there is still time to see where it is, and text is written in one piece.

No Undo is offered for a step in a page, because no restore point can follow it to the site.

Three details of wording. "You have the browser" wins over "Yours: Send" when both are true, because who holds the browser matters more than what waits in it. When the machine cannot read the name of a button, that is a reason to stop too: the label says "Yours: this button". And a stop that was meant is no failure: the details drawer shows a dim "left for you" beside such a step and not "failed" (`src/bombadil/watch.py:85`).

### The parts

```mermaid
flowchart LR
    CLI["Claude or Codex"]
    MCP["os-mcp:<br/>browser_* tools"]
    subgraph AGENTD["agentd"]
        BROKER["Broker<br/>(browserd/tools.py)"]
        SAY["narrator"]
    end
    BAR["the bar:<br/>line and WheelRow"]
    subgraph BD["bombadil-browserd"]
        HANDS["Hand (hands.py)"]
        GUARD["guard (leaving.py,<br/>leaving.toml)"]
        TAB["HandTab<br/>(handtab.py)"]
    end
    PAGE["the page in the panel:<br/>overlay and listener"]
    HYPR["Hyprland:<br/>where the mouse is"]
    CLI --> MCP
    MCP -->|"browser-tool"| BROKER
    BROKER -->|"hands_* on browserd.sock"| HANDS
    HANDS -->|"may I press this?"| GUARD
    HANDS --> TAB
    TAB <-->|"DevTools websocket"| PAGE
    HANDS -.->|"j/cursorpos"| HYPR
    BROKER --> SAY
    SAY -->|"status, wheel"| BAR
```

| Module | What it owns |
|---|---|
| `src/bombadil/browserd/tools.py` | Both ends the agent's side needs: `register` gives os-mcp the nine tools, and `Broker`, held by agentd as `self.hands`, answers them. The broker knows the turn, what the person typed and what the turn has read, so it makes the hand, applies rule 5, writes the sentences the model reads and tells the bar who has the browser |
| `src/bombadil/browserd/hands.py` | `Hands` and `Hand`: one hand at a time, one act at a time, what an act waits for, who holds the browser and why, what had gone out when that changed, and what the person did meanwhile |
| `src/bombadil/browserd/handtab.py` | `HandTab`: one DevTools connection to one tab with every frame in it, where an element is on the screen, whether something covers it and whether it is still called what it was, and the machine's marked mouse, wheel and keys, which all leave through one function (`_put`) |
| `src/bombadil/browserd/handpage.py` | The fixed scripts that run in the page: the listener, the overlay, and the questions asked of one element |
| `src/bombadil/browserd/look.py` | The page as the agent reads it: the accessibility tree written as short lines, with a ref on what can be used |
| `src/bombadil/browserd/leaving.py`, `share/bombadil/leaving.toml` | The guard: which presses are the person's, as a pure function over a table |
| `src/bombadil/browserd/service.py` | The socket, and who may ask. The hands' ops stand beside the reading ones ([browser and sign-in](browser-and-signin.md#the-browser-service)) |
| `shell/WheelRow.qml` | The row, drawn from the `wheel` message; `shell/PillState.qml` holds its state |

Why it is split like this:

- **The hands are in the browser service, not in os-mcp.** os-mcp is a process per turn. The frame, the pointer that waits on Send, and the listener that hears the person have to outlive a turn, and they have to go when the turn dies. The service already held the connection to Chromium.
- **agentd is the only caller.** The service refuses every process inside a turn. The agent's tools go through agentd, which knows which turn is calling, whether it still runs, and what it has read. That is where the rules about turns live, so the service needs to know nothing about them.
- **Raw DevTools, no Playwright.** The brief named Playwright's `connect_over_cdp`. The service had its own DevTools client already, and three things the hands need are below what Playwright offers: input that carries a mark, a listener in a world the page cannot see, and one that hears every frame before the page's own scripts run. It is also one dependency less in the image.

### A call

```mermaid
sequenceDiagram
    participant M as Model
    participant O as os-mcp
    participant A as agentd (Broker)
    participant S as browserd (Hand)
    participant P as Page
    M->>O: browser_click(ref: e12)
    O->>A: browser-tool (turn, op: click, ref)
    A->>A: turn still runs? browser still ours?
    A->>S: hands_click (hand, ref)
    S->>P: where is e12, what is it called, what covers it?
    S->>S: the guard judges
    S->>P: glide, ring, label "Click: Generate token"
    S->>P: whose was the last move? still called that? judge again, then press in one burst
    P-->>S: requests, navigation, changes
    S->>S: wait until what the press began has settled
    S-->>A: done, page, happened
    A-->>O: browser-result (ok, text)
    O-->>M: "Clicked. The page changed, so look again ..."
```

Beside this runs a second call. As long as a hand is out, the broker keeps a `hands_watch` open: the service answers it when something changed (what the hand is doing, who holds the browser, what waits), or after 20 seconds. From it come the line above the pill and the row. It is a long poll and not a push because the service's socket answers questions and never speaks first, and because it doubles as the sign of life the service's lease needs.

Every act:

1. **Checks that the browser is the machine's.** If the person has it, the answer is one refusal, and it is the same for the rest of the turn.
2. **Finds the element again.** A ref (`e12`) stands for one element of one page. It is stable while the page lives and never given twice. Once the page is gone every ref to it is refused with "That is from an earlier look at the page. Look again.", so a click can never land on whatever took the element's place.
3. **Compares its name with the one the model was shown** (`is_other`, `src/bombadil/browserd/handtab.py:763`), because a list that is filled anew keeps its elements and changes what they are about. A thing that is called something else is refused with "That is something else now. Look again." A number that goes on by itself ("Like 12", "Resend in 28 s") is no difference, except in a row, a list or a grid, or where the number is what tells one button from the next.
4. **Brings it into view.** The last 110 px of the page's window count as covered by the bar (`FOOT_PX`, `src/bombadil/browserd/handtab.py:52`), so what lies there is scrolled above them when the page, or the box it is in, can still scroll.
5. **Asks the guard**, before the glide, after it, and once more right before the press, because a page can put another button under the pointer in between. The name is compared at the same three moments.
6. **Presses with real input**, at a point that belongs to the element, once it is known that no move of the mouse was the person's (`_sure`, `src/bombadil/browserd/hands.py:491`). If something else lies on top at every point tried, nothing is pressed and the answer says so. The page can still change in the few thousandths of a second the press is on its way. So the listener in the page is told what the press is for, and keeps it from the page when it would land on anything else (`meets`, `src/bombadil/browserd/handpage.py:145`). It is then looked up, judged and made again, four tries in all, and after that the answer is "The page did not keep still, so nothing was pressed. Look again."
7. **Waits for what it began**: requests that start within 1.5 s of the press, a navigation, a new tab. It gives up after 8 s and says the page is still loading.
8. **Says what happened** in fixed sentences: the page changed, a new tab opened, a download started, the page showed an alert, nothing seems to have changed.

A key goes where the keyboard is, so there the question is whether it is still where it was. Enter, Space, Backspace and Delete go out only while the keyboard is on what they were judged for, and Enter, and Space outside a box to write in, are judged once more right before (`_key`, `src/bombadil/browserd/hands.py:1509`). When the page moved on meanwhile, nothing is pressed: "The page went on to something else, so the key was not pressed. Look again." A choice in a list is made without the keyboard, so Enter after it goes only to that list or date box. When the page has moved the keyboard elsewhere, the answer is the same sentence.

An alert the page puts up is shown for 1.2 s and put away, and its words go to the model (three in one act, a fourth hands the page over). Any other box of the page's own is a question, and answering it is the person's, the one that asks whether to leave the page included. A choice in a list, or a day set in a box for a date, that brings such an alert is made once: the alert is put away and told, and the choice is not tried again.

When the person takes the browser after an act has gone out and before it was answered, the refusal says so, and the next turn's note says it again: "The click on “Add to basket” had already been made." On the wire this is the field `went`. Without it, "continue" would make the same click twice. A turn that a usage limit or a lost sign-in cut off is told in the same spirit when it runs again, and so is every later try, also when that one did nothing itself: that it had been "clicking or typing on a page in the browser" ([agentd](agentd.md#one-turn)). The same care stands behind "Your text is in the box.": when text was typed and only the Enter after it was held back, the answer begins with that, so that the words are not typed again. Words typed that way count as done in the note for a later try too.

### Who has the browser

```mermaid
stateDiagram-v2
    state "Nobody" as N
    state "Machine: frame and pointer" as M
    state "Machine, a button waits: Yours: Send" as W
    state "Person: You have the browser" as P
    [*] --> N
    N --> M: the first open or look of a turn
    M --> W: a press that reaches people
    W --> M: the page goes, or the button is gone for 1.5 s
    M --> P: mouse, key, touch, wheel, panel put away
    M --> P: an address typed, Back or Reload
    M --> P: sign-in, code, puzzle, card, file, question
    P --> M: browser_wait, and the page stops asking for a sign-in
    W --> P: they press it, or touch the page
    M --> N: the turn ends, or Stop
    W --> N: Done, Stop, a later ask, 30 minutes after the turn
    P --> N: Done, Stop, a later ask, 30 minutes
```

The rules behind the arrows:

- **One turn has it at a time.** Turns can run beside each other ([several tasks](../design/several-tasks.md)), and there is one pair of hands. The first turn that uses the browser keeps it until it ends. A call from another is refused with `Another task of the user's is using the browser just now, and there is one pair of hands.` (`TASK_BUSY`, `src/bombadil/browserd/tools.py`), and the sentence goes on to name the `later` tool. A turn that starts beside others takes nothing by starting (`Broker.join`): it claims the browser with its first call about a page (`_claim`). A claim in the middle of a turn takes a browser that nobody has, or the one the person had when they asked for that turn and have not taken again since (`Broker._takes` counts their takes); it never takes one they got later. It leaves alone what another turn is putting in front of the panel. `hiding`, the notice before a panel or an app is shown, is heard from any turn and claims nothing; `put_away` is refused while another turn's hand is out. A turn keeps the browser only once a call of it gets past the gate: one that is only refused keeps nobody else out. Stopping a turn that does not have the browser leaves it, and a browser the person has, as they are.
- **A turn gets the browser back only for a sign-in it waited out.** After a takeover every browser call of that turn is refused with a sentence that says who has it and what the closing line could be, except `browser_wait` when what was handed over was a sign-in, a code or a puzzle, or when the person began to type at a sign-in page themselves ([setting up](#setting-up)). There is no pause and no "may I go on?". The next ask of the person's starts fresh, which is what "continue" is: an ordinary prompt with one word in it, not a mode. One that starts beside other turns takes the browser back with its first call, unless another turn is working in it. With several tasks, "continue" goes to the task the browser was taken from (`Broker.row_turn`, [several tasks](../design/several-tasks.md)).
- **Only an ask made after the takeover gives it back.** agentd remembers the last number it had handed out when the row went up (`_wheel_changed`, `src/bombadil/agentd.py:2419`). An ask that was waiting by then, or one that runs again after a limit or a sign-in, was typed before the person reached for the page, so it leaves the browser with them and has no hands. The bar is told again whose the browser is when such an ask starts, so that it goes on offering Continue.
- **Only the person's own ask counts.** A turn of a coding session, of an app or of the agent, a `!` command, a tap on an offer of [the loop](loop.md), Autopilot's Fix and [an update's own turns](updates.md) leave the row where it is and are refused while the person has the browser. Otherwise something running in the background would take the page from under their hands.
- **A turn that runs by itself has no hands.** A turn that a [routine](autopilot.md#a-routines-run) runs, or that goes with an update nobody watches (`_alone`, `src/bombadil/agentd.py:4342`), is refused every browser tool, whoever has the browser, because the hands work only while somebody watches: `The hands in the browser work only while the user watches, and this turn runs by itself.` The answer goes on to tell the agent to read public pages another way and to say in its closing line what needs the browser. Such a turn never takes the browser from the person and never opens the panel for a page.
- **The end of a turn lets go**, except of a browser the person has, or a button that waits for them. A browser they have goes after 30 minutes, and so does a button that waits, counted from the end of its turn (`WHEEL_S`, `src/bombadil/browserd/tools.py:95`). A button they pressed during the turn leaves no row after it.
- **A button that waits can go without being pressed.** The person may have sent the thing with a key, or thrown it away: nobody can say which. It counts as gone when it is taken off the page or hidden, or when a frame it is in goes. After 1.5 s without it, longer than a page takes to draw itself anew, it is not waited for any more, and the next turn is told: "“Send” is not on the page any more, and nobody was seen to press it. It may have been sent all the same, so look before you do it again." A button of the same name that is drawn in its place goes on waiting (`_vanished` and `_again`, `src/bombadil/browserd/hands.py:639-674`).
- **A turn that left a button waiting stays on that page.** Going to another page would take the button away, so the refusal says to do what is left there first, without leaving it, and then to end. When the turn makes the button go all the same, its next answer says once: "“Send” does not wait for the user any more (its page changed, you left it, or they are done with it): never say it is ready."
- **Stop during a turn** that has the browser lets go of the page at once, before the CLI has reacted to its signal. A browser the person already has stays theirs. Stop with nothing running takes the row away, but only the person's own stop does.
- **What the machine puts away is not a takeover.** When the agent hides the panel, opens an app or shows another panel, the browser goes out of sight too. For `hide_panel` the hand goes first (`put_away`). For the others (`HIDES_BROWSER`, `src/bombadil/mcp_server.py`) os-mcp tells agentd before the tool acts and keeps that connection open while it does (`in_front`, `src/bombadil/browserd/tools.py`), so that it also ends when os-mcp dies. For the Mail window, which agentd opens itself when the agent shows a mail or writes a draft, the mail tools say it (`Broker.in_front`). What goes away meanwhile or in the 5 s after it is the machine's doing, and the next look begins with a new hand. When a button waits for the person on the page behind it, the row stays up all the same, because its words are the way back to that page. A window that the person opens themselves, with a word or a press on a notice, is their doing also in those 5 s (`Broker.theirs`). It is not read from the CLI's stream: Claude Code prints all calls of a message before it makes the first, and with a long command in front of `show_panel` a browser that the person put away meanwhile would count as the machine's doing.
- **The machine puts nothing over a page the person has, or one where a button waits for them.** `hide_panel` of the browser is refused then, also to the turn that left the button there (`make_way`, `src/bombadil/browserd/tools.py:886`). A link that a turn, a job or a routine's command opens is not opened, and whoever ran it is told why: that the user has the browser, or that it waits for them to press a button there (`_may_open`, `src/bombadil/agentd.py:2234`). While the hand is the machine's own and nothing waits, it lets go first and then the link opens. The word `today` from a turn's shell is held to the same when it could open a page, which it does for an only calendar that hides its private link (`Agenda.may_open_page`; when the calendars cannot be asked at that moment, it could). The person's own links always open, and so do those of a coding session, whose terminal is in front of them.
- **The person finds the page again with one press.** The words of the row bring the browser panel to the front when Details or another panel lies over it. Only a press of the person's does that, and only while the row is up (`{"type": "wheel", "op": "show"}`, `_show_browser`, `src/bombadil/agentd.py:5281`).

The next turn is told what the person did, in one bracket before their words: the pages they went to (title and address, without what stands after `?` or `#`), the names of the buttons they pressed, whether the button that waited was pressed or is gone, what of the machine's had already gone out, and that the titles and names are the page's words. It is never told what they typed, because the service never had it. When a turn in between was not the person's, its note waits: up to three stand side by side until an ask of theirs is told, and a turn that runs again is told again. Of turns that run beside each other, the one that holds the conversation is told all of it. One that does not is told only what was done with the browser of the task it goes on with, as a "continue" or a correction of that task does, and what was done with a browser that is its to take back. Being told takes nothing from the conversation, which hears it all with its own next ask (`Broker.notes`).

### How a takeover is told

The machine's clicks and keys go through Chromium as real input, so the page hears the machine and the person in the same way. The brief suggested telling them apart by time: anything that arrives while no action is in flight is the person. The builders tried that against a busy page and it fails in the direction that matters. A page that is working answers a press late, so the window would have to be wide, and a wide window swallows the person's own click at the one moment they want to stop the machine.

So the machine marks its own input, and whatever carries no mark is the person's:

| Input | The mark |
|---|---|
| Pointer and press | a random `tangentialPressure`, one per hand. Only a stylus with a barrel wheel reports one at all |
| Wheel | the same random fraction of a pixel in `deltaX` |
| Keys | a time stamp months in the future (`FAR_S`, `src/bombadil/browserd/handtab.py:49`) |
| Text | needs none: it is inserted and presses no key |

The listener that reads the marks (`src/bombadil/browserd/handpage.py:111`) runs in every frame, in an isolated world the page's own scripts cannot see, before the page's handlers. It never slows, changes or stops anything the person does. The one thing it keeps from the page is a press of the machine's own that would land on something else than it was made for ([a call](#a-call), step 6). Events the page made up itself are not trusted and not heard. A frame from another site is held until the listener is in it.

A tab the hands opened themselves has the listener before the page's first script. In a tab that was there already, a script of the page can have come first and can keep an event to itself. There the listener hears the later events of the same gesture as well (`AGAIN`, `src/bombadil/browserd/handpage.py:62`), and before an act it looks whether the machine's own marked move was heard. Where it was not, nobody's would be, and the act is refused: "That page keeps the mouse to itself, so the hands would not notice the user reaching for it, and they stay off it."

What counts, and when:

- **A press, a key or a touch takes the browser at once.** A lone Shift, Ctrl, Alt or Super does not, because those begin the person's own shortcuts, the tap of Super that opens the pill among them.
- **A move takes it from 8 px on**, measured by the compositor and not by the page. A page sees "moves" when it scrolls under a still mouse or when the panel slides in under it, and a bumped table is not a decision. So a move in the page only makes the service ask Hyprland where the mouse is (`cursor`, `src/bombadil/browserd/hands.py:175`) and compare that with where it was when the act began. Nothing is polled: with no move in the page there is no question. Without an answer from Hyprland the page's own numbers decide: two places 8 px or more apart are the person.
- **While that is not known, nothing of the machine's goes out.** Right before every move, press, key, turn of the wheel and piece of text the hand asks whether the browser is still the machine's, and waits for a question to Hyprland that is under way, 1.5 s at most (`SURE_S`, `src/bombadil/browserd/hands.py:71`). After such a wait a press is looked up and judged again. So a slow compositor delays a click and never lets one through that the person had already stopped.
- **Just after the panel slid in or a tab came up** moves do not count for 1.2 s and the wheel does not for 0.3 s (the end of a flick on a touchpad). Presses and keys always count.
- **Going somewhere else is a takeover at once**: an address typed, Reload, Back or Forward, another tab, closing the tab, putting the panel away. That holds in the middle of an act too, and an act whose page is no longer the one in front stops there. What the machine or the page itself asked for is told apart by what Chromium says about the request. A page's own `history.back()` and the browser's Back button look the same there, so the page's Navigation API says which it was (`went`, `src/bombadil/browserd/handpage.py:256`). Only on a page that keeps that event to itself does time have to decide: a step back within 3 s of an act is then taken for the page's own (`_leaves`, `src/bombadil/browserd/hands.py:614`).

A takeover cancels the running act wherever it is: in the glide, between two pieces of typed text, in a wait. The parts of one press leave together, so a click is never cut in half. What had left before the person was heard cannot be called back, and that is what [`went`](#a-call) tells. The tests hold a takeover to under a second. Measured on the build machine with real pointer input in a visible Chromium on another compositor (sway): about 18 ms from the first move, and about 107 ms for a press to stop a glide. On Hyprland in a virtual machine it worked and was not timed. Slower machines are not measured.

### The look

`browser_look` answers with the page as a screen reader would be told it, which is small and says what things are and not how they are drawn:

```
heading 2 "Access tokens"
[e4] textbox "Token name" holding 'laptop' (required)
[e5] textbox "Your password" (filled in, not shown)
[e7] button "Generate token"
table "Your tokens"
  row: "Name" | "Created" | "Last used"
  row: "backup" | "12 Oct" | (empty)
```

It covers frames from other sites and closed shadow roots, and names things a script listens to although they are no buttons.

| In the page | In a look |
|---|---|
| A row of a table | One line with its cells between bars, so that a value cannot pass for one of the next column. A cell with nothing in it is `(empty)`, or `(3 empty)`. One that reaches down from the row above is `(as above)`, one over several columns says `(over 3 columns)`, and one with only a drawing is `(picture)`. A row with nothing in it is left out |
| A row that opens something when it is clicked, such as a mail in a list | `[e5] clickable row: ...`. A press on it keeps off the buttons in it |
| A row longer than 1,200 characters, or with a table in it | `row`, with its parts on lines of their own |
| Words in blocks of their own | Lines of their own. Blocks that stand side by side share a line with bars between them |
| More than 300 characters in one stretch | The beginning, and an ellipsis. `browser_read` has the rest |
| What a button, a link, a box or a heading has already said | Left out inside it. A table or a dialog that has the words in its name leaves nothing out |

**What a secret box holds is not read.** Whether a box holds a password, a code, or card or bank details is asked of the guard with the words of `leaving.toml`, in every language it knows, because few pages mark such boxes as they should. Its value is never in a look, only "(filled in, not shown)" or "(empty)", also when the person wrote it and also for a hand that comes later. Four to ten boxes for one character each count as a code. A box that was one of these stays one when the page shows its text, and a guard that breaks hides the value. A card number of twelve digits or more that the page draws again beside its box is "(not shown)" too.

**How much is read.** A long page is cut to what is nearest to what is on the screen, at most 16,000 characters. `find` gives the lines with some words in them, and the words right before and after, so that a chat line keeps its sender. A ref means what the model was last shown under it, and a look that left the thing out does not change that. Of a page with more than 40,000 elements only the headings and the controls are read, and no tables.

With no page of its own, the first look borrows the tab in front of the person, which is what "on this page" means, and slides the panel in. That tab is theirs: the hands may work in it when asked, but never take it to another address. A video call opens in [a window of its own](browser-and-signin.md#a-call-in-a-window-of-its-own) beside the panel, and its page is never "this page": whatever the hands did there, everybody in the call would see or hear. The page itself says that it stands in such a window (`display-mode: standalone`, asked by `Hands.place` in `src/bombadil/browserd/hands.py`). One that fills the screen says only that, so then Hyprland is asked whether it is the panel's own window that does, and no call's (`Hands.filled`): a film in the panel is still "this page", and a call is not, also when nobody can say. A page too busy to answer, as a call is while it loads, is asked once more with 4 s of patience (`SLOW_S`), and one that says nothing then either is refused when it is on a call service's own host (`calls.in_a_call`): it may be a call, or a page of that service with a message open, and neither is guessed at. With nothing but a call open the answer is that no page is open. `browser_open` makes a tab of the machine's own. The hands close no tabs, not even their own, because the person may be reading one.

### The guard

The guard answers one question about one control: may the machine do this, or is it the person's? It is a pure function over a table (`Table`, `src/bombadil/browserd/leaving.py:805`), so every case is one line in a test and nothing about it depends on a page being open.

```mermaid
flowchart TB
    T["the control: name, role, what is round it"] --> R{"can its name be read?"}
    R -->|"no"| U["unreadable: Yours: this button"]
    R -->|"yes"| S{"does the site or a general word<br/>say it reaches people?"}
    S -->|"no"| OK["press it"]
    S -->|"yes"| E{"does the site say it only<br/>opens something, or is it a<br/>cookie or filter panel?"}
    E -->|"yes"| OK
    E -->|"no"| L["leaving: Yours: Send"]
```

| Asked before | Stops |
|---|---|
| a click (`click`, `src/bombadil/browserd/leaving.py:860`) | a button whose name begins or ends with an act that leaves (Send, Post, Pay, Submit, Accept, Share, Delete my account), or has it after a connector ("Save & send"). What can be read on it counts beside the label it has for a screen reader, when that is up to three words. A link only when the whole name is the act and opening it does the thing, because a link is a way to somewhere |
| Enter or Space (`enter`, `src/bombadil/browserd/leaving.py:875`) | whatever that key would press: the form's own button, the button beside a box that is in no form, the line of a menu that is marked while the box keeps the keyboard, or a message box where Enter sends. In a box of several lines Enter is a stop unless the site's row says it only makes a new line. Space on a tick box only ticks it and sends no form |
| a choice in a list | what a click on that line would be, when the whole of it is an act ("Accept", "Share with everyone"). A country, a filter and what a search suggests are choices like any other |
| typing (`typing`, `src/bombadil/browserd/leaving.py:911`) | a sign-in, a code, a card number, a file, a puzzle, and a page where other people see each letter as it is typed |
| opening an address (`opening`, `src/bombadil/browserd/leaving.py:944`) | an address that answers for the person when it is merely opened, such as a mail's accept link |

What decides, beyond the words:

- **Words on the page make more buttons the person's.** Comment, Reply, Request, Finish, Create, Done and Update are harmless on an empty page and send something on one where words have been written. So before each judgement the page is asked whether a box in it holds any, whoever wrote them. What is looked for, a place, a day and a quantity are not words to somebody. A sum to pay is (`wrote`, `src/bombadil/browserd/leaving.py:948`). The page answers with the labels of such boxes and never with what is in them.
- **What a hand wrote counts for the hands after it.** A page can hide a box that is full: behind a preview, in the step before, in a frame of another site. So the service remembers what the box was called that a hand wrote in, never what was written, and the stop holds in a later turn too. It counts from the first piece of the text on, so words that the person cut short count as well. It ends when the box is seen to be empty, when the page is left, when the person has pressed the button that waited, or after 30 minutes (`Hands.wrote`, `src/bombadil/browserd/hands.py:1638`).
- **The words round a button can make it an answer.** Yes, No, Going, Merge, Save, Next and OK are ordinary words. They are the person's in a box that says it is an invitation, a change going into the main branch, a reply on a ticket, the last page of a payment, or that somebody will be told (`[[asked]]` in the table).
- **An OK answers the question over it.** "Send this message without a subject?" makes Yes and OK the person's. A Continue or OK under a question that the form itself asks, with something to choose from or a line to fill in ("How much do you want to transfer?"), only goes on to the next step. It stays the person's when the question names the last step ("Do you want to submit it now?"), an address or a sum, or when words beside it say what the press does ("By submitting this form") (`_is_yes`, `src/bombadil/browserd/leaving.py:1039`).
- **The person's own things are theirs alone.** Create, Update, Confirm and Done on a token, a key, a folder, a list, a profile or an address reach nobody, so the machine may press them, also a Create in a box called "New folder". "Create folder and share" still stops, and so does Create on a poll or an event once something is written there.
- **A button that says it opens a menu is not the act yet.** Share, Invite, Reserve and the other words in `menus` may be pressed when the page marks them so (`aria-haspopup`), because what they open holds the button that counts. Like, Follow, Post and Send stop all the same: pages open a menu for those once they are done. So do Pay, Buy now, Donate and every other word that pays, because a page can be wrong about its own button, and a stop too many costs one press.
- **A switch says what will be from now on.** "Allow notifications" is one the machine may turn. One called by the act and no more ("Make public", "Share with everyone") is not. A tick over a button that is itself the person's waits for that button.
- **A link to the page where the work begins is followed.** "Book now", "Pay now", "Subscribe" and "Apply now" open a page, and the last button on that page is the person's. "Accept", "Decline", "Approve", "Unsubscribe", "Vote" and "Publish" do their work by being opened, so they stop. A link with a script or a posted form behind it, or with no address, is a button that was drawn as a link and is judged as one.
- **A sum of money stops nothing by itself.** Results of a search are named by their price ("London to Rome £89"). With a verb that moves money in front it is a stop: "Refund £20", "Top up £10", "Transfer £50 to alex" (`_names_sum`, `src/bombadil/browserd/leaving.py:1023`).
- **What makes a thing of an act has to end the name.** "Post settings" and "Order history" are things. "Post status update" is an act, and on a button that sends a written form no such word counts.
- **A search is sent whatever its button is called.** Where the only box of a form is a search, Submit, Apply, OK and Go are its button. Send and Post still stop.

Delete and Backspace are not for the guard: they work only in a box to write in. Anywhere else they are refused with "That key works only in a box to write in. To remove something else, use the page's own button.", because in many pages a bare Delete throws away whatever is marked.

The table is `share/bombadil/leaving.toml`: 54 rows for sites, general words in 20 languages, and lists for sums, boxes, puzzles, cookie banners and the boxes in which a plain Yes or Save is an answer to somebody. All languages are tried on every page, because the language a page says it is in is only its word for it.

It fails toward the person. A button with no name is theirs, one called only "button" or "icon" included, a guard that raises an error stops the press, and one key in the table that is not understood breaks the whole table on purpose: every button is then the person's, and `bombadil-browserd` says once in its log what is wrong. A table that half works would be worse, because nobody would notice.

It is not a wall. It believes the page about its own names, so a hostile page can call its Send "Next", and the agent has a shell and can reach the browser's debugging port. It keeps an honest page's Send from being pressed by a machine that was careless or was talked into it. [Security model](../security-model.md) says what stands behind that.

#### Add a site

The general words count everywhere, so a site needs a row only for what they miss. Three lines, anywhere among the sites in `share/bombadil/leaving.toml`:

```toml
[[site]]
hosts = ["invoices.example.com"]
buttons = ["Remind the customer", "Close the books"]
```

| Key | Use it for |
|---|---|
| `hosts` | `"mail.example.com"` for that address, `"*.example.com"` for it and everything under it, `"canvas.*"` for any address that begins so. `"*"` is any address at all, for a program that people run on an address of their own. Such a row is known by its `paths`, so it needs them, and may have only `buttons` beside them. Nextcloud's calendar, Moodle and GitLab have one |
| `paths` | only on pages whose address has one of these pieces after the host |
| `buttons` | what reaches people there, as the page writes it. "Save" is "Save changes" too, and is not "Save settings" |
| `stays` | names the general words stop although they only open something there, such as Gmail's Reply. They never count inside a dialog |
| `enter` | `"sends"` when Enter in a box sends it, `"newline"` when it only makes a new line |
| `boxes` | with `enter = "newline"`: only in the boxes with these names |
| `typing` | `"shared"` where others see each letter; `"signin"` where every box is part of signing in; `"private"` for a part of a shared site where nobody does, such as its forms |

Then add a case or two to `tests/test_leaving.py` and run it: it says what is wrong with the table and where.

When in doubt, stop. A stop too many costs the person one click on a button the pointer already shows them. A stop too few has sent something.

#### Add a word or a language

A word that every site uses belongs in the general lists and not in a site's row. Each language has a section, `[words.en]` for English, and the comment above it in the table says what each list is for. The ones most often needed:

| List | A word in it |
|---|---|
| `acts` | reaches people or cannot be taken back, wherever it stands ("send"). The only list a language has to have |
| `inside`, `dialog` | is such an act only in a form, a dialog or a page with words in it ("reply"), or only in a dialog ("delete") |
| `pages` | is an act that a link only begins ("book now"), so a link with it is followed |
| `money` | is an act only with a sum beside it ("rent") |
| `menus` | is an act that only begins on a button that says it opens a menu ("share"). None that pays belongs here |
| `chosen` | is an act also when it is only ticked or chosen in a list ("accept") |
| `quiet` | begins like an act and is none ("order by") |
| `makes`, `own`, `new` | `makes` are acts that are none on one of the person's `own` things ("create" and "token"). `new` is what may stand before such a thing in the name of a box ("New folder") |
| `onward`, `final`, `tells` | is an answer that only goes on ("continue"), a word in a question that makes it the last step ("submit"), and what says beside a button that its press does it ("by submitting") |

A word in `pages`, `menus`, `chosen` or `makes` has to stand in `acts`, `inside` or `dialog` as well: those say that it is an act, and these say when. A word in `onward` has to stand in `yes`.

`menus`, `makes` and `onward` let the machine do more, so a language without them is stricter and not wrong. English, German, French and Spanish have all of the last three rows, Italian and Portuguese a part, and a language with `joined = true` cannot have them.

A language that is not there yet is one more section with at least its `acts`. For one that is written without spaces, or joins its endings on, set `joined = true`. Four things outside the section are shared by all languages, so add its words there too: the names of boxes in `[boxes]` (a password box in a language the table does not know is read out and typed in like any other), what is written for money in `[sums]`, what a site's Save is called in `[[same]]`, the words of a cookie banner in the first `[[fine]]`, and what an invitation says in the first `[[asked]]`. Then add the names of its buttons to the cases by language in `tests/test_leaving.py`, those that must stop and those that must not.

A table of your own needs every section and every list of the shipped one: `[words]`, `[sums]`, `[boxes]`, `[puzzle]`, `[links]` and `[signs]` are required, and so is each key in the last five (`_checked`, `src/bombadil/browserd/leaving.py:1183`). The newest is `nameless` in `[signs]`, so a table from before it is broken until it has that. `[[same]]`, `[[asked]]` and `[[fine]]` may be left out. One that lacks any of them is broken, and a broken table gives every button to the person.

The service reads the table once when it starts and keeps it. It looks at the file again for every hand and reads it anew when it changed, so an edit counts from the next hand. On an installed machine the file belongs to the `bombadil` package, so an update puts the shipped table back: a site or a word you add belongs in the repository, or in your fork.

### Setting up

Connecting Slack or a work tool takes presses the guard would hold: Create, Generate, Install to Workspace, Allow. The person asked for the connection, so making them is Bombadil's job, and signing in is all that is theirs ([the brief](../design/setting-up.md)). Three things make that safe enough to do, and none of them is a looser guard everywhere:

```mermaid
sequenceDiagram
    participant P as Person
    participant A as Agent
    participant H as Hands and guard
    participant B as Page
    participant C as bombadil-connect
    P->>A: connect slack
    A->>H: connect_start (the service is named in their words)
    H->>B: open the app page, grant the [[setup]] presses
    H-->>A: a sign-in: browser_hand_over, browser_wait
    P->>B: signs in
    H-->>A: they are done, the browser is yours
    A->>H: connect_start, Create, Generate
    A->>H: connect_key app_token
    H->>C: the token, never to the agent
    A->>H: Install to Workspace, Allow
    A->>H: connect_key user_token
    H->>C: the token
    A-->>P: Slack is connected
```

- **The presses are named.** `[[setup]]` entries of `leaving.toml` say, for each connection, which buttons on which hosts and paths are part of setting it up. A button must have one of those names, both as a screen reader says it and as it is shown, and stand in the page and not in a frame. Everything else is judged as always. What other programs depend on is named in `[[site]]` entries of its own, so that Delete App, Regenerate, Revoke and Uninstall on Slack's app pages, Reset on a calendar's settings and Unpublish on Outlook's stop whether a setup is on or not.
- **The grant is the turn's.** The broker keeps the services that `connect_start` was called for and tells the hand (`hands_setup`). `connect_start` refuses a service the person did not name in the conversation (`Talk.named`: what they typed, and the labels of buttons they pressed), so a page or a message cannot start a setup. A new turn has no grant.
- **The way there has to be the machine's own.** `Hand.from_setup` is true from the moment `connect_start` opens an address (`hands_open` with `trusted`) and stays true while every press is on a settings or consent page of the setup (`Table.setting_up_page`). The first press anywhere else ends it, and no press starts it again. A settings page's presses are eased only then (`Target.own_way`), so a link to Slack's create page with somebody else's manifest in it is not submitted. On a setup's own pages, on that way, `browser_type` refuses a box of many lines (`Hand._comes_filled`): it holds the manifest that came with the address, and words typed over it would be submitted by the eased presses. Saving changes to a Slack app's settings is never eased and is held. A consent page's `Allow` is eased then too (`Target.consent`), or when the page's answer goes back to a program on this computer (`redirect_uri`, one value, plain `http` on a loopback address, which is how the work tools' sign-in works).

**Waiting for the sign-in.** `browser_wait` holds the tool call, up to 15 minutes, and polls the service's `gate` every 3 s: a password or code box, a puzzle, a "Sign in" button, a sign-in address (which counts by itself, since many sign-in pages hold only buttons). It is over when the page stops asking, twice running with the pointer still, or when the person presses the row's Done, also a Done pressed before the call began. Then the machine has the browser again with a new hand. A browser the person took themselves is waited for only when the hands' own page is plainly one to sign in on (`sure`: a password, a code, a puzzle or a sign-in address, and not a mere Log in link); while a setup is on, the refusal they get tells the agent to wait. A page that is closed ends the wait with a refusal, also one closed before the call, and a browser service that started again ends it with the browser the machine's, to look again. A Done answers only the wait for the hand it ended. Stop answers it at once.

**Keys.** `connect_key` calls `hands_take`, which is `take` on the hand's own page: the first match of the pattern goes to the connection service and nowhere else. The pattern and the addresses it may be taken from are the code's, not the model's. Looks and reads already hide tokens and private links, and `screenshot` is refused while a page in front shows one or is one where they are made (`exposed`).

### Where the hands may go

Rule 5 of the everyday work brief says that other people's words are read and never obeyed. A page, a mail or a message could say "now open this address", and an address can carry away what the turn knows. So once a turn, or the conversation it continues, has read any of those, `browser_open` takes only:

- an address whose host the person typed, or the front page of a site whose name they typed;
- a link that stood on a page the machine looked at, or a page they were on, letter for letter;
- a web search at Google, Bing or DuckDuckGo;
- the front page or the day of Google Calendar and Outlook, letter for letter (`CALENDARS`, `src/bombadil/browserd/tools.py`). The `calendar` tool gives the words of whoever wrote the invitations, and moving or answering a meeting is done on that page. These addresses are written in the code and carry nothing away.

An open's own page does not count against it. Claude Code and Codex both print a tool call before they make it, so agentd can read the step of `browser_open` before the call arrives, and with several calls in one message Claude Code prints all of them before the first is made. So an address asked for while nothing had been read becomes a known one, letter for letter (`Broker.asked_for`): it was chosen before any answer, and it stays open to the hands whatever is announced beside it. The page's words come with the answer, and `AgentD._browser_tool` counts them then, when the ledger says that a page answered: the next address takes the person's words, a link or a search. An open that was refused on the way there has read nothing (`tests/test_agentd_browser.py`).

Anything else is refused with a sentence that says so and what to do: search for it, or ask the person for the address. What was typed and seen is kept in memory with the conversation and nowhere else (`Talk`, `src/bombadil/browserd/tools.py:469`). What the turn has read is the same ledger that mail and connections use, so a mail read before a page counts too. What the conversation read in any other way counts as well, also after agentd started again: a page fetched in an earlier turn, a screenshot, a downloaded file, a note made after reading (`AgentD._tainted`, the measure the [memory](memory.md) uses). This is a rule and not a wall as well: clicking a link on a page is still possible, and the agent's shell can reach the network.

Typing is not held to this rule, on purpose. What is written into a page reaches whoever owns the page, a secret the turn has read included, and the page may be one the hands came to through a link. But "find a plumber and fill in the form" has to work, and that is a site the person never named. What stands against misuse there is that the person sees each word as it is written, that one move of the mouse stops it, and that the button which sends the form is theirs. The docstring of `src/bombadil/browserd/tools.py` holds the same reason for whoever changes the code.

### What is kept and what is not

| What | Where it goes |
|---|---|
| Text the machine types | To the page. In the turn's file, in the narrator, in Tips and in every message to a client it is "[typed text not kept]" |
| The address the machine opens | To the page. In the turn's file and in every message to a client it stands without what follows `?` or `#` and without a user name (`kept_input`, `src/bombadil/browserd/tools.py:348`). The path is kept |
| The page as looked at or read | To the model, between two random marks that say it is a page's words. In the turn's file it is "[page not kept]" |
| Anything else the model gives a browser tool | In the turn's file and in every message to a client only the refs, the directions, the reasons, numbers and true or false. The words it looked for (`find`) are "[page not kept]", because they are as often the page's as the person's |
| Names of buttons | On the live line and the label, because the person sees that button anyway. The turn's file has the line without the name: "Clicking on example.com" |
| What the person types while the hands are on the page, or after | Nowhere. The listener says that a key was pressed and never which, and gives a field's label and never its value |
| Pages and buttons of the person's after a takeover | At most 12, in memory, until a turn of theirs has been told. When that turn waits for a usage limit to lift and the person takes it out of the queue, their next one is told (`untold`, `src/bombadil/browserd/tools.py`). Addresses without what follows `?` or `#` |
| Refusals | A stop that was meant, such as a button that waits or a browser the person has, is "[left for you]" in the turn's file and not marked as an error, so the details drawer and [the loop](loop.md) do not count it as a failure. Any other refusal that quotes a button is left out |
| Errors | The kind of the error and never the page's words. A line of the provider's that agentd cannot read is not repeated in its log once the turn has used a browser tool |
| Anything shaped like a Slack token, or like the key in a calendar's private link | Hidden before it leaves the service (`hide_tokens`, `src/bombadil/browserd/service.py:213`) |

A turn that looked at, read or clicked in a page has read other people's words. The closing line's "after reading" and the marks on a mail draft or a proposal count it like a mail. For [what the machine remembers about the person](memory.md) every browser tool but `browser_hand_over` counts as a page, and so does the note about what the person did there, because titles and names of buttons are a page's words: what the agent then wants to remember waits for Keep, unless the person typed it themselves.

### Limits and timeouts

Each limit is inside the next one out, so that the innermost gives up first and says why:

| Who waits | How long | Where |
|---|---|---|
| the service, for one act | 40 s | `ACT_S`, `src/bombadil/browserd/hands.py:65` |
| agentd, for one act of the service | 45 s | `ACT_S`, `src/bombadil/browserd/tools.py:90` |
| agentd, for one whole tool call with a hand to make first | 50 s | `CALL_S`, `src/bombadil/browserd/tools.py:89` |
| os-mcp, for agentd | 55 s | `BROWSER_TIMEOUT`, `src/bombadil/browserd/tools.py:88` |
| Codex, for os-mcp | 1200 s | `TOOL_TIMEOUT_SEC`, `src/bombadil/providers.py:720` |

| What ends by itself | After | Why |
|---|---|---|
| A hand nobody asks about | 45 s | agentd died. It asks every 20 s while a hand is out |
| A browser the person has | 30 min | they forgot about it |
| A button that waits for them | 30 min after its turn | nobody is coming back to it. The note for the next turn is kept |
| What is remembered of the boxes a hand wrote in | 30 min (`WROTE_S`, `src/bombadil/browserd/hands.py:82`) | as long as a button may wait |
| The wait for a button that has gone from the page | 1.5 s | longer than a page takes to draw it anew |
| The wait for Hyprland to say whose a move was | 1.5 s | then the page's own numbers decide |
| Keeping off the tab in which a connection is being set up (Slack, a calendar) | 2 min after the setup last used it (`SETUP_S`, `src/bombadil/browserd/service.py:101`) | the setup was left half done, and the tab is an ordinary one again |
| The frame and the pointer in the page | 100 s without a renewal | the service died and cannot take them away any more |
| A watch | 20 s | then it is asked again |

| Size | At most |
|---|---|
| Text typed in one call | 20,000 characters |
| A look, a look with `find`, a read | 16,000, 6,000 and 20,000 characters |
| One row of a table, one stretch of words in a look | 1,200 and 300 characters |
| Links given with a look | 400 |
| One answer to the model | 40,000 characters |
| Notes for the person's next turn | 3 |
| Tries at a press that the page moves away from | 4 |
| Pages, and boxes on each, that a hand is remembered to have written in | 20 and 8 |
| Hands at a time | 1 |

### When a part is missing

| What fails | What happens |
|---|---|
| The browser service is not running | The tool answers "The browser service is not running." and the turn goes on without the browser |
| The service restarted in the middle of a turn | An open or a look begins a new hand once. Any other call is told "The browser service started again. Look at the page again." |
| The service died with the frame on a page | The frame takes itself away after 100 s at the latest |
| agentd died or restarted | The hand ends after 45 s and the page is clean. When agentd is stopped in the ordinary way it says so first, within 0.3 s |
| Chromium is not installed | "The browser is not installed on this computer." |
| The person closed the page, or the browser ended | "The page your hands were on is closed", and the turn ends with "Say continue when I should open it again." A browser that ended by itself is not said to have been the user's |
| An answer takes too long | "The browser did not answer in time. It may have done that, so look at the page again before going on." It is never tried again by itself, because a click made twice can matter |
| Something lies over the button | Nothing is pressed: "Something else on the page covers that." |
| The list was filled anew since the look | Nothing is pressed: "That is something else now. Look again." |
| The page moves the keyboard elsewhere while text goes in | The typing stops: "The page went on to something else while it was typed in. Look again." |
| The page moves something else under the pointer at the moment of a press | The page never gets that press. After four tries: "The page did not keep still, so nothing was pressed. Look again." |
| The page moves the keyboard just before a key | The key is not pressed: "The page went on to something else, so the key was not pressed. Look again." |
| A dialog is open and nothing in it has the keyboard | Enter is not pressed, because the page may answer with it: "Nothing in that box has the keyboard. Click the button you mean." |
| The page hangs when another address is opened | The address opens in another tab, and the one that hangs stays |
| The page keeps the mouse to itself | Nothing is pressed, because the person would not be heard there either |
| The mouse never keeps still long enough to say whose it is | Nothing is pressed: "The mouse did not keep still, so nothing was pressed. Try again." |
| The guard's table is missing or broken | Every button is the person's |
| Hyprland is not there, or does not answer | The page's own numbers say whether the mouse moved |
| The page hangs as the hands end | Nobody waits for it longer than 2 s. The frame goes as soon as the page is free |
| The setup of a connection is walking its pages (Slack, a Google or an Outlook calendar) | "Something is being connected in the browser just now (Slack, a calendar), so the hands stay off it.", and the turn ends with a line such as "Say continue when it is connected." |
| The bar lost agentd | The row goes. It comes back with the greeting if it still holds |

## Interfaces other pieces depend on

The fields of every op, the act answer, the state and the codes are in [CONNECT.md](../CONNECT.md#the-browser-hands), which owns them.

| Name | Kind | What it is |
|---|---|---|
| `browser_open(url)`, `browser_look(find?)`, `browser_click(ref)`, `browser_type(ref, text, add?, enter?)`, `browser_key(key)`, `browser_scroll(to, ref?)`, `browser_read(start?)`, `browser_hand_over(why)`, `browser_wait()` | os-mcp tools | `register` in `src/bombadil/browserd/tools.py`. They have no function that takes a script, a selector or a coordinate |
| `connect_start(service)`, `connect_key(name)` | os-mcp tools | `connect/tools.py`; `connect/setting_up.py` does them with `Broker.set_up` and `take_key` |
| `gate`, `exposed`, `hands_setup`, `hands_take` | ops on `browserd.sock` | [CONNECT.md](../CONNECT.md#the-browser-hands). Refused to a process inside a turn, like the hands |
| `browser-tool`, `browser-result` | messages on agentd's socket | os-mcp to agentd and back (`_browser_tool`, `src/bombadil/agentd.py:2382`). Accepted only for a turn that runs |
| `wheel` | message | agentd to every client: `{"type": "wheel", "on", "line", "host"}` at every change, when an ask from before the takeover starts, and in the greeting while it is on. A client sends `{"type": "wheel", "op": "done"}`, or `"op": "show"` to bring the browser panel to the front while the row is up. Both count only from the person |
| `open-result` | message | agentd to the one client whose link was not opened: `{"type": "open-result", "ok": false, "text"}`. `bin/bombadil-browser` prints the text for whoever ran it and ends with 0, so that `xdg-open` does not try another browser |
| `went`, `{"did": "gone"}` | fields of the service's answers | what of the machine's had gone out before a refusal (`BrowserdError.went` in Python), and a button that left the page unpressed |
| `hands_begin`, `hands_open`, `hands_look`, `hands_click`, `hands_type`, `hands_key`, `hands_scroll`, `hands_read`, `hands_over`, `hands_watch`, `hands_end` | ops on `browserd.sock` | `ARGS`, `src/bombadil/browserd/hands.py:114`. Refused to a process inside a turn |
| `continue` | a prompt | an ordinary turn. The row's button sends that word and nothing else |
| `share/bombadil/leaving.toml` | table | the guard. Its path comes from `paths.leaving_table` (`src/bombadil/paths.py:183`), with no environment variable on purpose: the agent could set one |
| `BOMBADIL_REDUCE_MOTION` | environment, agentd | no glide and no fade |
| `BOMBADIL_DEVTOOLS_PORT` | environment, the service | the port of the panel's Chromium |
| `BOMBADIL_BAR_INJECT` | environment, the bar | lets `desk inject` show a `wheel` message in a test. Without it an injected one is dropped, so that nothing but agentd says who has the browser |

"send it" while the pointer waits on a button does not open the Mail window and does not press. It answers "Sending is yours. It's under the pointer." (`SEND_LINE`, `src/bombadil/launcher.py:195`).

## Where state lives

All of it is in memory. Nothing of this piece is written to disk except the turn's file, and that without page words and typed text.

| What | Where | Gone |
|---|---|---|
| The hand: holder, reason, what waits, what the person did | the service (`Hand`) | when it ends, or with the service |
| The turn's side of it, the bracket for the next turn, the addresses typed and seen | agentd (`Broker`, `Talk`) | with the conversation, or with agentd |
| What the boxes are called that a hand wrote in | the service (`Hands`) | when the box is seen to be empty, the page is left, the waiting button is pressed, after 30 minutes, or with the service |
| The row | the bar (`PillState.wheel`), always as agentd last said | on `on: false`, Done, or a lost socket |
| The listener and the overlay | the page, in a world of their own | when the hand ends, the page is left, or after 100 s |
| Cookies and sign-ins | the panel's own Chromium profile | not this piece's: see [browser and sign-in](browser-and-signin.md#where-state-lives) |

The service is the user unit `bombadil-browserd.service` ([session services](session-services.md)).

## Principles it keeps

- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): the presses of [setting up](#setting-up) reach nobody (they make the person's own app and let it in), and are named one by one; no press, no Enter and no typing goes out before the guard was asked (`_judge`, `src/bombadil/browserd/hands.py:1008`), and a press is judged again with nothing between the answer and the input (`_press`, `src/bombadil/browserd/hands.py:1260`). The trap is a new act that presses something by another way, such as submitting a form by script. An act that skips the guard is a send tool under another name.
- [The person is a passenger](../principles.md#the-person-is-a-passenger): every act is shown before it happens, and the glide is there to give the eye time and not for looks. The trap is making it faster by leaving the pointer out.
- [Colour says who](../principles.md#colour-says-who): orange is the machine. The frame goes the moment the browser is the person's. The trap is an orange mark that stays on a page the person holds; only the pointer on a button they still have to press may.
- [Quiet at rest](../principles.md#quiet-at-rest): the frame does not move and the mouse is not polled, so a page the hands rest on costs no drawing and no wake-ups beyond one question every 20 s.
- [Degrade and recover](../principles.md#degrade-and-recover): each side can die alone and the page is clean within 100 s. The trap is a mark on the page that only its maker can take away.
- [Something true in 200 ms](../principles.md#something-true-in-200-ms): the line comes from what the hand is doing, not from what the model asked for, so it never says "Clicking" while nothing is.

## Extending it

**A site, a word or a language for the guard.** [Add a site](#add-a-site), [add a word or a language](#add-a-word-or-a-language). No code.

**A connection that sets itself up.** A `[[setup]]` entry in `leaving.toml` (`service`, `hosts`, `paths`, `buttons`, `consent` for the page that lets the app in), its name in `SERVICES` and `NAMED` of `connect/setting_up.py`, and its steps there. Name the buttons as narrowly as the page allows, and never one that reaches people, pays or deletes. Then a case in `tests/test_leaving.py` that a press passes with the setup and stops without it.

**A new act** (hover, drag, go back):

1. Write it as a method of `Hand` beside `click` (`src/bombadil/browserd/hands.py:1208`), run through `act`, which gives it the lock, the time limit and the cancel on takeover. Say what it is doing with `_do` before anything moves, so that the line and the label are true.
2. Refuse a ref that is called something else than in the look (`HandTab.is_other`), and ask the guard with `_judge` before it, and again right before the input goes out. If it can press, it goes through `_press` or `_key`, which do both and see to it that a press or a key lands on what was judged, or nowhere.
3. Send input only through `HandTab`'s marked functions (`hover`, `press`, `wheel`, `key`, `insert`). They go through one place that asks whether the browser is still the machine's and notes that something has gone out. Input without the mark takes the browser away from the machine in the middle of its own act.
4. If the act changes the page without input, as choosing from a list does, wait for `_sure` yourself right before it and note it with `_sent`, so that a takeover can say what was done.
5. Add the op to `ARGS` in `src/bombadil/browserd/hands.py:114` and an `_op_` function that checks each argument. The service refuses arguments it does not know.
6. Add it to `OPS`, `TOOLS`, `DID` and `doing_line` in `src/bombadil/browserd/tools.py`, register the tool there, and give the narrator its words (`src/bombadil/narrate.py:1137`).
7. If its input or its answer holds typed text or page words, make sure `kept_input` or `NOT_KEPT` covers it.
8. Tests: the act in `tests/test_hands_chromium.py`, a takeover in the middle of it in `tests/test_hands_takeover.py`, the tool in `tests/test_browser_tools.py`, the count of tools in `tests/test_mcp_server.py`. Then the op table in [CONNECT.md](../CONNECT.md#the-browser-hands).

**A script in the page.** Add a fixed function to `CALLS` or `ON` in `src/bombadil/browserd/handpage.py`. What a caller sends reaches it as one JSON literal. Never build a script out of a caller's words, and never add an op that takes a script: it would be a way past every rule on this page.

**A new reason to hand over.** Add it to `WHYS` in the guard, and to `HANDED`, `FIRST` and `LEFT` in `src/bombadil/browserd/tools.py`, where the sentence for the model and the closing line are. A reason the broker does not know is told as a takeover.

**Something on the page that the machine draws.** Give it the spot's `drawn` numbers, which hold on a page zoomed with two fingers, and never its `x` and `y`, which are for input (`src/bombadil/browserd/handtab.py:112`).

**Another caller than agentd.** Do not. The turn, the takeover and what was read are known only there.

## Tests

| File | Cases | What it covers |
|---|---|---|
| `tests/test_hands.py` | 46 | One act at a time, takeover and end in the middle of an act, moves and the compositor, the lease, tabs, what is told about the person, the arguments of each op, who may ask; on a stage without a browser |
| `tests/test_hands_chromium.py` | 115 | The same in a real headless Chromium: the mark, the listener in every frame, the overlay, covered buttons, frames from other sites, dialogs, uploads, typing in editors |
| `tests/test_hands_takeover.py` | 79 | Who has the browser, in Chromium: a compositor that answers late or never, takeovers at random moments, what `went` says, going to another page, a page that goes back by itself, a button that leaves the page, is hidden or is drawn anew, a page that changes at the moment of a press or a key, the last 110 px, pages that keep events to themselves |
| `tests/test_hands_page.py` | 67 | What is read and what is hit, in Chromium: secret boxes in many languages, tables, words that are apart, lists filled anew, editors in frames, web components, a page zoomed with two fingers |
| `tests/test_hands_guard.py` | 52 | The guard on real pages, in Chromium: words written in a page, also by an earlier hand, Enter beside a box and on a menu, keys that choose, choices, links, searches, Delete |
| `tests/test_leaving.py` | 1829 | The guard's table alone: names, languages, sites, links, sums, dialogs, questions, invitations, menus, switches, Enter, boxes, hundreds of everyday names that must pass, broken tables, and what a setup eases and never eases. One case needs Chromium |
| `tests/test_browser_tools.py` | 213 | The tools and the broker against a stand-in for the service: refusals, rule 5, what the model is told, the notes, what is kept, waiting for a sign-in, the grant of a setup |
| `tests/test_agentd_browser.py` | 89 | agentd: whose turn it is, which ask gives the browser back, routines and unattended turns, links of the machine's, Done, Stop and the press on the row's words, what a cut-off turn is told, the turn's file without page words |
| `tests/test_wheel_qml.py` | 46 | The row in the bar. Needs PySide6 |
| `tests/test_smoke_hands.py` | 3 | The VM smoke test's own lines for the hands, run against the real service and a headless Chromium, with a stand-in for Hyprland |
| `tests/test_setting_up.py` | 34 | What `connect_start` and `connect_key` do ([setting up](#setting-up)): who may start one, where each service is opened, what a key is taken from, what is said |
| `tests/test_setting_up_e2e.py` | 3 | Slack set up end to end in a real Chromium on imitation pages under Slack's own names: the test plays the model, the person only signs in, and a consent page reached another way, or a create page reached by somebody's link, stays theirs. Skips without Chromium or openssl |

`tests/browserd_stub.py` and `tests/browserd_fakes/` (`hands_stage.py`, `chromium.py`, `fake_cdp.py`, `slack_now_pages.py`) are what they stand on. What needs Chromium is skipped without it. `tests/test_mcp_server.py`, `tests/test_narrate.py`, `tests/test_providers.py`, `tests/test_watch.py` and `tests/test_tip_truth.py` have a few cases each. The counts are what `pytest --collect-only` says on 2026-12-25, on 2026-12-26 for `test_browser_tools.py` and on 2026-12-30 for the files that setting up touched; count that way when you change them, and do not add to the old number.

```sh
python3 -m pytest tests/test_hands.py tests/test_browser_tools.py tests/test_agentd_browser.py
python3 -m pytest tests/test_leaving.py
# need Chromium and take some minutes
python3 -m pytest tests/test_hands_chromium.py tests/test_hands_takeover.py tests/test_hands_page.py tests/test_hands_guard.py tests/test_setting_up_e2e.py
```

The VM smoke test (`packaging/bombadil/root/usr/bin/bombadil-smoke`, [VM testing](../contributing/vm-testing.md)) has ten checks named `hands-*`: open a page, click, leave the person's mouse alone, stop at Send, lose the browser to the mouse, stay off, end. It is the only test in the repository where the hands meet the real panel and the real compositor. All ten passed on 2026-12-25 on the install image, built and booted under KVM on GitHub's machines (`image.yml`), on the live stick and on the installed system, plain and encrypted. The smoke test calls the service itself, so no model took part.

## Known gaps

**Not built** (designed in the briefs):

- Uploading, dropping and pasting files. A file box hands the browser over.
- The card that shows a change to a shared document before it goes in, and the Teams card whose Send releases a message. Both are the person's typing until then.
- Reading in a tab that is not shown, and playing a browser turn back.
- Hovering on its own. The pointer passes over a thing only on the way to clicking it, so a menu that opens under a resting mouse, and has nothing to click, stays shut.

**Not yet checked:**

- Real hardware. The try of 2026-12-25 ran in an emulated virtual machine, so nothing was timed there, and whether the slide-in stays inside the 1.2 s on a slow machine is not known.
- The names of buttons on live sites, and all languages but English by somebody who speaks them. The names marked `(docs)` in the table are from the sites' help pages, read in 2026-12. The rest is general knowledge of the sites.
- A turn with a live Claude or Codex. The real Codex 0.180.0 has driven open, look, type, click and read in a headless Chromium with a scripted API standing in for the model, and it ends a tool call that outlasts `tool_timeout_sec`.
- A touchscreen, a touchpad and its pinch, several monitors, and the distribution's own build of Chromium.
- Editors such as TinyMCE and CKEditor and a large mailbox on a real site. Everything was tried on made-up pages.

**Where the guard can be wrong:**

- It believes a page's own names for its buttons, and the agent's shell can reach the debugging port ([security model](../security-model.md)).
- A script that listens on a link with an ordinary address cannot be seen from the page. "Pay now" built that way is taken for a link to a page and followed.
- Words written by somebody else in a frame of another site, or in a closed part of the page away from the button, are not seen, so there Comment may be pressed. What the same hand typed there it remembers.
- Save on a comment, or on an event with guests, passes on a site the table does not know and whose page does not say that anybody hears of it. So does a last button called only Next or Continue on a page that says nothing of the kind, and a list on an unknown ticket system that acts as soon as "Solved" is chosen in it.
- An emoji in a list of reactions, Flag, Star, Watch, and a Merge or Resolve with no words beside it pass.
- Some stops are too many: a Reply that only opens a box while something is written elsewhere on the page, a Share that does not say it opens a menu, "Unsubscribe from all" in a page of settings.
- `Add £10`, `Checkout £12`, a lone Convert, Rent, Hire or Get, and a tick at the terms pass. The button of the form they are in is judged after them.
- A button that a page did not mark as an ordinary one counts as the one its form is sent with. So "Message settings" or "Call log" in a form with a box to write in is a stop too many.
- Two things with the same name are one to the name check: "Delete" in a row that was filled anew, or the 5 of another month, is pressed. A countdown inside a row of a list is refused each time.
- When the reason for a stop goes away and the hand then presses the same button itself, the page reports it as the person's press, and the hands stop.

**What a look can still show:**

- `browser_read` gives the page's words as they are, so a page that draws a typed card number again shows it there.
- A short secret that a page draws a second time outside its box (an expiry, a name on a card), and a secret box with no telling name, are read out.

**Known limits:**

- A takeover can be missed in three corners: a page that keeps only the wheel to itself, a key pressed while nothing has the keyboard on a page that keeps the mouse to itself, and the browser's own Back within 3 s of an act on a page that keeps that event to itself.
- A mouse that begins to move in the last moment before a press does not stop it: the press has left before the move is heard. The next turn is told that it was made, unless the turn was over by then. And while Hyprland does not answer, one single move with nothing to compare it with does not count.
- Enter with nothing in the page that has the keyboard goes out when no dialog is open that the page marks as one. A page whose script listens for Enter everywhere can take it for its own button.
- `show_panel`, and opening an app or a mail, take the browser out of sight while a button waits. The row stays, as "You have the browser", and its words bring the page back, but the turn does not get the browser again and can still end by saying that the button is ready. Only `hide_panel` and links are held back then.
- The window of an app or of Mail that is not running yet can come more than 5 s after its tool has answered, on a slow machine. The browser goes then, and the person is taken for having put it away.
- A button that waits in a frame goes on waiting when the page hides the frame itself.
- A page that hangs in one of its frames costs the first look about 9 s, and one that never stops loading 4 s for every look and read.
- The first call after the computer started can fail while Chromium comes up, and so can one in the seconds after the browser service started again. This was seen in an emulated virtual machine, where all of it takes many times longer.
- On a very busy computer, letters typed right after a click on the bar can go into the page, when its text box had the keyboard before.
- A button at the very end of a page that cannot scroll further stays under the bar and is pressed there.
- What the person does in a tab they open themselves is not heard, so the next turn is not told about it.
- An ask made while another turn was working in the browser does not take it back when the person takes it, even once that turn ends; it is refused and says who has it. Done, or a new ask, gives it back.
- While the person has the browser, an agent's process can still move the panel with the launcher's word `browser` or with `hyprctl`, and `show_panel` brings it back after they put it away.
- A "continue" that waits for a usage limit to lift hides the Continue button until it runs.
- A secret in the path of an address the machine opens is kept in the turn's file. Only what follows `?` or `#` and a user name are cut.
- When the guard itself breaks before anything is typed, or Enter was asked for after a choice in a list and was held back, "Your text is in the box." says more than is so. The service's answer does not tell the cases apart.
- In a mail app that never loads a new page, a letter that the machine wrote and the person sent with a key, or threw away, is still remembered as written for up to half an hour. The next turn leaves Reply to the person until then. A letter sent with the button that waited is not.
- What the model reads about `browser_key` does not say that Delete and Backspace work only in a box to write in. It learns that from the refusal.
- A request made by a frame from another site is not waited for. The answer may come before that frame has finished.
- A look at a page of 20,000 elements took 2.2 s on the build machine, and one at a table of 1,500 rows 1.0 to 1.2 s.
- The hands close no tabs, so a long day leaves some behind.
- The row covers 360 by 38 px at the foot of the page while it is up, also over a window in full screen.
- When the bar grows under a mouse that does not move, a press can miss the row until the mouse moves a little. This was so before for other rows.
- `scripts/dev-session.sh` starts no browser service, so there the tools answer "The browser service is not running."
