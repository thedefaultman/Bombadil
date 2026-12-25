# Browser hands

> **Status:** Partly shipped: the hands, the takeover, the guard and the row above the pill are built and tested in a real headless Chromium. Uploading and pasting files, the card for shared documents and a few smaller things are designed, and three things are not yet checked: a real Hyprland desktop, live sites, and a turn with a live model ([what is built](#what-is-built))  
> **Code:** `src/bombadil/browserd/tools.py`, `src/bombadil/browserd/hands.py`, `src/bombadil/browserd/handtab.py`, `src/bombadil/browserd/handpage.py`, `src/bombadil/browserd/look.py`, `src/bombadil/browserd/leaving.py`, `src/bombadil/browserd/service.py`, `src/bombadil/browserd/client.py`, `src/bombadil/browserd/cdp.py`, `share/bombadil/leaving.toml`, `shell/WheelRow.qml`, `shell/PillState.qml`, `shell/shell.qml`, `src/bombadil/agentd.py`, `src/bombadil/mcp_server.py`, `src/bombadil/narrate.py`, `src/bombadil/launcher.py`, `src/bombadil/providers.py`, `src/bombadil/paths.py`  
> **Design:** [the passenger brief](../design/passenger-brief.md#3-the-machines-hands-in-the-browser-and-taking-the-wheel), piece 3; [the everyday work brief](../design/everyday-work-brief.md#the-rules), rules 2, 3 and 5, [the hand-over](../design/everyday-work-brief.md#the-hand-over-one-look-one-wording) and item 4 of [what comes after](../design/everyday-work-brief.md#after-these-in-order). The contract the code comments point to is [CONNECT.md](../CONNECT.md#the-browser-hands)  
> **Verified:** 2026-12-25 against the branch that adds it, at `cc595b0` on top of `main` at `524ced4`. Read in full: the browser hands' own modules, `WheelRow.qml` and the unit. Read in the parts this piece changed: `agentd.py`, `narrate.py`, `mcp_server.py`, `launcher.py`, `providers.py`, `paths.py`, `PillState.qml` and `shell.qml`. Of `leaving.toml` the head, the sites and the boxes were read, not every word of every language. Counted by running: the tools of os-mcp (39 on that branch, 44 with what `main` had by then), and the tests of each file. The tests were run by the people who built the parts and not again for this page, and the times under [How a takeover is told](#how-a-takeover-is-told) that say "measured" are theirs

The machine can use a web page for the person: it opens a page in the browser panel, reads it, clicks, types, scrolls and picks from lists, while the person watches an orange frame round the page and an orange pointer that glides to each thing before it is pressed. Moving the mouse takes the browser over, and saying "continue" gives it back. At a button that reaches another person or cannot be taken back (Send, Post, Pay, Submit, Accept), and at a sign-in, a code or a puzzle, the machine stops and it is the person's press.

It exists because the web is where the machine acts in the person's own accounts, so it is what most needs to be seen and what undo can least follow. That gives the three ideas the code is built on: nothing happens in a page that is not shown, the person's hand always wins, and the last step toward other people is never the machine's.

![A page called Access tokens in the browser panel, with a thin orange frame round it. An orange pointer stands on a blue button, and a small label beside it says "Click: Generate token".](../screens/browser-hands/working.png)

## What is built

| Part | Status |
|---|---|
| Eight tools for the agent: open, look, click, type, press a key, scroll, read, hand over | Built, tested in a real headless Chromium |
| The orange frame, the gliding pointer with its ring and label, the line above the pill that says each step | Built |
| Taking over by mouse, key, touch or wheel, and by putting the panel away; the row with Continue and Done | Built. The mouse was tried with real pointer input on another compositor (sway), not yet on Hyprland |
| The guard: which buttons and boxes are the person's, as a table a person can add a site to | Built. The names of buttons are not yet checked on the live sites |
| Rule 5: after reading other people's words, only known addresses | Built |
| No hands in a routine's turn, since nobody watches it | Built |
| Choosing a file in a page, dropping or pasting one, uploading a download again | Designed. A file box is the person's (`file`) |
| The card that shows what changes in a shared document and who can see it, before it goes in | Designed. Typing in a shared document is the person's (`shared`) |
| The card for a Teams message whose own Send releases it | Designed |
| Playing back the steps of a browser turn ("Watch again") | Designed |
| A real Hyprland session with the real panel, live sites, a turn with a live Claude or Codex | Not yet checked |

## How it works

### What the person sees

| Moment | What is on the screen |
|---|---|
| The machine starts on a page | The browser panel slides in. A 3 px orange frame lies round the page, and it does not move or pulse. The line above the pill says "Opening example.com" |
| It reads the page | "Looking at example.com" or "Reading example.com". Nothing moves in the page |
| It clicks | The pointer glides to the button in 0.35 s, a ring goes round the button, the label says "Click: Generate token", and 0.18 s later it presses. The line says "Clicking “Generate token” on example.com". The label stays for 1.4 s |
| It types | The label says "Type: Search" and the line "Filling “Search” on example.com". The text appears piece by piece, at most about two seconds for the longest. In a password box the page itself shows dots |
| It picks from a list, or sets a date or a slider | The label says "Choose:" with the choice, or "Set:" with the name of the box |
| It comes to a button that reaches people | The pointer glides to it and stays there, labelled "Yours: Send". The row above the pill says "Yours: Send". The machine goes on with what else is left on the page and ends its turn with a line that says it is ready |
| The person moves the mouse over the page, clicks, types, scrolls or touches it | The frame fades out in 0.25 s, the pointer goes (only one that waits on a button stays), and the machine stops in the middle of what it did. The row says "You have the browser" with **Continue** and **Done**, and the line says it once. The turn finishes whatever else it was doing and ends with one line that says what is left, then "say continue" |
| A sign-in, a code sent to a phone, a picture puzzle, a card number, a file to choose, a question the page asks in a box of its own | The same row, without the mouse having moved. The closing line says what is left: "Sign in, then say continue." |
| The person says "continue", or presses Continue | An ordinary turn starts. The row goes, the machine looks at the page first, and it knows which pages the person went to and which buttons they pressed |
| The person presses Done, or says "stop" with nothing running | The row goes. The page stays as it is |

![A page after the person moved the mouse over it: the orange frame is gone. The orange pointer that waits on the Send button is still there, labelled "Yours: Send".](../screens/browser-hands/taken.png)

![A page with a message box the machine has filled in. The orange pointer rests on the Send button with a ring round it, and the label beside it says "Yours: Send".](../screens/browser-hands/yours.png)

Under reduced motion (`BOMBADIL_REDUCE_MOTION=1`, or the browser's own setting) nothing glides or fades: the pointer is at the button at once. With the first it also rests there 0.4 s before the press, so that there is still time to see where it is, and text is written in one piece.

No Undo is offered for a step in a page, because no restore point can follow it to the site.

Two details of wording. "You have the browser" wins over "Yours: Send" when both are true, because who holds the browser matters more than what waits in it. And when the machine cannot read the name of a button, that is a reason to stop too: the label says "Yours: this button".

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
| `src/bombadil/browserd/tools.py` | Both ends the agent's side needs: `register` gives os-mcp the eight tools, and `Broker`, held by agentd as `self.hands`, answers them. The broker knows the turn, what the person typed and what the turn has read, so it makes the hand, applies rule 5, writes the sentences the model reads and tells the bar who has the browser |
| `src/bombadil/browserd/hands.py` | `Hands` and `Hand`: one hand at a time, one act at a time, what an act waits for, who holds the browser and why, and what the person did meanwhile |
| `src/bombadil/browserd/handtab.py` | `HandTab`: one DevTools connection to one tab with every frame in it, where an element is on the screen and whether something covers it, and the machine's marked mouse, wheel and keys |
| `src/bombadil/browserd/handpage.py` | The fixed scripts that run in the page: the listener, the overlay, and the questions asked of one element |
| `src/bombadil/browserd/look.py` | The page as the agent reads it: the accessibility tree written as short lines, with a ref on what can be used |
| `src/bombadil/browserd/leaving.py`, `share/bombadil/leaving.toml` | The guard: which presses are the person's, as a pure function over a table |
| `src/bombadil/browserd/service.py` | The socket, and who may ask. The hands' ops stand beside the reading ones ([browser and sign-in](browser-and-signin.md#the-browser-service)) |
| `shell/WheelRow.qml` | The row, drawn from the `wheel` message; `shell/PillState.qml` holds its state |

Why it is split like this:

- **The hands are in the browser service, not in os-mcp.** os-mcp is a process per turn. The frame, the pointer that waits on Send, and the listener that hears the person have to outlive a turn, and they have to go when the turn dies. The service already held the connection to Chromium.
- **agentd is the only caller.** The service refuses every process inside a turn. The agent's tools go through agentd, which knows whose turn it is, whether it still runs, and what it has read. That is where the rules about turns live, so the service needs to know nothing about them.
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
    S->>P: look and judge again, then press, all in one burst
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
3. **Asks the guard**, before the glide, after it, and once more right before the press, because a page can put another button under the pointer in between.
4. **Presses with real input**, at a point that belongs to the element. If something else lies on top at every point tried, nothing is pressed and the answer says so.
5. **Waits for what it began**: requests that start within 1.5 s of the press, a navigation, a new tab. It gives up after 8 s and says the page is still loading.
6. **Says what happened** in fixed sentences: the page changed, a new tab opened, a download started, the page showed an alert, nothing seems to have changed.

An alert the page puts up is shown for 1.2 s and put away, and its words go to the model (three in one act, a fourth hands the page over). Any other box of the page's own is a question, and answering it is the person's, the one that asks whether to leave the page included.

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
    W --> M: the page or the button goes
    M --> P: mouse, key, touch, wheel, panel put away
    M --> P: sign-in, code, puzzle, card, file, question
    W --> P: they press it, or touch the page
    M --> N: the turn ends, or Stop
    W --> N: Done, Stop, their next turn, or pressed after the turn
    P --> N: Done, Stop, their next turn, 30 minutes
```

The rules behind the arrows:

- **A turn never gets the browser back.** After a takeover every browser call of that turn is refused with a sentence that says who has it and what the closing line could be. There is no pause and no "may I go on?". The next turn the person asks for starts fresh, which is what "continue" is: an ordinary prompt with one word in it, not a mode.
- **Only the person's own turn gives it back.** A turn of a coding session, of an app or of the agent, and a `!` command, leaves the row where it is and is refused while the person has the browser. Otherwise something running in the background would take the page from under their hands.
- **A routine has no hands.** A turn that a [routine](autopilot.md#a-routines-run) runs is refused every browser tool, whoever has the browser, because it runs by itself and the hands work only while somebody watches: `The hands in the browser work only while the user watches, and this turn runs by itself.` The answer goes on to tell the agent to read public pages another way and to say in its closing line what needs the browser. Such a turn never takes the browser from the person and never opens the panel for a page.
- **The end of a turn lets go**, except of a browser the person has, or a button that waits for them. Those stay with the row until the person does something about them. A browser they have goes after 30 minutes. A button that waits has no time limit of its own.
- **Stop during a turn** lets go of the page at once, before the CLI has reacted to its signal. A browser the person already has stays theirs. Stop with nothing running takes the row away, but only the person's own stop does.
- **What the machine puts away is not a takeover.** When the agent hides the panel, opens an app or shows another panel, the browser goes out of sight too. For `hide_panel` the hand goes first (`put_away`). For the others (`HIDES_BROWSER`, `src/bombadil/agentd.py:430`) agentd knows for the length of the call and 5 s after it that the machine did it, and the next look begins with a new hand.

The next turn is told what the person did, in one bracket before their words: the pages they went to (title and address, without what stands after `?` or `#`), the names of the buttons they pressed, whether the button that waited was pressed, and that the titles and names are the page's words. It is never told what they typed, because the service never had it.

### How a takeover is told

The machine's clicks and keys go through Chromium as real input, so the page hears the machine and the person in the same way. The brief suggested telling them apart by time: anything that arrives while no action is in flight is the person. The builders tried that against a busy page and it fails in the direction that matters. A page that is working answers a press late, so the window would have to be wide, and a wide window swallows the person's own click at the one moment they want to stop the machine.

So the machine marks its own input, and whatever carries no mark is the person's:

| Input | The mark |
|---|---|
| Pointer and press | a random `tangentialPressure`, one per hand. Only a stylus with a barrel wheel reports one at all |
| Wheel | the same random fraction of a pixel in `deltaX` |
| Keys | a time stamp months in the future (`FAR_S`, `src/bombadil/browserd/handtab.py:49`) |
| Text | needs none: it is inserted and presses no key |

The listener that reads the marks (`src/bombadil/browserd/handpage.py:106`) runs in every frame, in an isolated world the page's own scripts cannot see, before the page's handlers, and it is passive, so it neither slows nor stops anything the person does. Events the page made up itself are not trusted and not heard. A frame from another site is held until the listener is in it.

What counts, and when:

- **A press, a key or a touch takes the browser at once.** A lone Shift, Ctrl, Alt or Super does not, because those begin the person's own shortcuts, the tap of Super that opens the pill among them.
- **A move takes it from 8 px on**, measured by the compositor and not by the page. A page sees "moves" when it scrolls under a still mouse or when the panel slides in under it, and a bumped table is not a decision. So a move in the page only makes the service ask Hyprland where the mouse is (`cursor`, `src/bombadil/browserd/hands.py:164`) and compare that with where it was when the act began. Nothing is polled: with no move in the page there is no question. Without Hyprland the page's own numbers have to do.
- **Just after the panel slid in or a tab came up** moves do not count for 1.2 s and the wheel does not for 0.3 s (the end of a flick on a touchpad). Presses and keys always count.
- **Putting the panel away, going to another tab, typing an address, going Back or closing the tab** is a takeover too, unless the machine did it.

A takeover cancels the running act wherever it is: in the glide, between two pieces of typed text, in a wait. The parts of one press leave together, so a click is never cut in half. The tests hold it to under a second. Measured on the build machine with real pointer input in a visible Chromium on another compositor (sway): about 18 ms from the first move, and about 107 ms for a press to stop a glide. Not yet measured on Hyprland or on slower machines.

### The look

`browser_look` answers with the page as a screen reader would be told it, which is small and says what things are and not how they are drawn:

```
heading 2 "Access tokens"
[e4] textbox "Token name" holding 'laptop' (required)
[e7] button "Generate token"
[e9] link "Documentation"
```

It covers frames from other sites and closed shadow roots, and names things a script listens to although they are no buttons. A long page is cut to what is nearest to what is on the screen, at most 16,000 characters, and `find` gives the parts with some words in them. Password, card and code boxes say only whether they are filled, and a box that once was a password box stays that way when the page shows its text. Of a page with more than 40,000 elements only the headings and the controls are read.

With no page of its own, the first look borrows the tab in front of the person, which is what "on this page" means, and slides the panel in. That tab is theirs: the hands may work in it when asked, but never take it to another address. `browser_open` makes a tab of the machine's own. The hands close no tabs, not even their own, because the person may be reading one.

### The guard

The guard answers one question about one control: may the machine do this, or is it the person's? It is a pure function over a table (`Table`, `src/bombadil/browserd/leaving.py:733`), so every case is one line in a test and nothing about it depends on a page being open.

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
| a click (`click`, `src/bombadil/browserd/leaving.py:783`) | a button whose name begins or ends with an act that leaves (Send, Post, Pay, Submit, Accept, Share, Delete my account), or has it after a connector ("Save & send"). A link only when the whole name is the act, because a link is a way to somewhere |
| Enter or Space (`enter`, `src/bombadil/browserd/leaving.py:796`) | whatever that key would press: the form's own button, or a message box where Enter sends. In a box of several lines Enter is a stop unless the site's row says it only makes a new line |
| typing (`typing`, `src/bombadil/browserd/leaving.py:832`) | a sign-in, a code, a card number, a file, a puzzle, and a page where other people see each letter as it is typed |
| opening an address (`opening`, `src/bombadil/browserd/leaving.py:865`) | an address that answers for the person when it is merely opened, such as a mail's accept link |

The table is `share/bombadil/leaving.toml`: 38 sites by name, general words in 20 languages, and a few lists for boxes, puzzles and cookie banners. All languages are tried on every page, because the language a page says it is in is only its word for it.

It fails toward the person. A nameless button is theirs, a guard that raises an error stops the press, and one key in the table that is not understood breaks the whole table on purpose: every button is then the person's, and `bombadil-browserd` says once in its log what is wrong. A table that half works would be worse, because nobody would notice.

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
| `hosts` | `"mail.example.com"` for that address, `"*.example.com"` for it and everything under it |
| `paths` | only on pages whose address has one of these pieces after the host |
| `buttons` | what reaches people there, as the page writes it. "Save" is "Save changes" too, and is not "Save settings" |
| `stays` | names the general words stop although they only open something there, such as Gmail's Reply. They never count inside a dialog |
| `enter` | `"sends"` when Enter in a box sends it, `"newline"` when it only makes a new line |
| `boxes` | with `enter = "newline"`: only in the boxes with these names |
| `typing` | `"shared"` where others see each letter; `"signin"` where every box is part of signing in |

Then add a case or two to `tests/test_leaving.py` and run it: it says what is wrong with the table and in which line. The service reads the table each time a hand begins, so a change counts from the next turn. On an installed machine the file belongs to the `bombadil` package, so an update puts the shipped table back: a site you add belongs in the repository, or in your fork.

When in doubt, stop. A stop too many costs the person one click on a button the pointer already shows them. A stop too few has sent something.

### Where the hands may go

Rule 5 of the everyday work brief says that other people's words are read and never obeyed. A page, a mail or a message could say "now open this address", and an address can carry away what the turn knows. So once a turn, or the conversation it continues, has read any of those, `browser_open` takes only:

- an address whose host the person typed, or the front page of a site whose name they typed;
- a link that stood on a page the machine looked at, or a page they were on, letter for letter;
- a web search at Google, Bing or DuckDuckGo.

Anything else is refused with a sentence that says so and what to do: search for it, or ask the person for the address. What was typed and seen is kept in memory with the conversation and nowhere else (`Talk`, `src/bombadil/browserd/tools.py:421`). What the turn has read is the same ledger that mail and connections use, so a mail read before a page counts too. This is a rule and not a wall as well: clicking a link on a page is still possible, and the agent's shell can reach the network.

### What is kept and what is not

| What | Where it goes |
|---|---|
| Text the machine types | To the page. In the turn's file, in the narrator, in Tips and in every message to a client it is "[typed text not kept]" |
| The page as looked at or read | To the model, between two random marks that say it is a page's words. In the turn's file it is "[page not kept]" |
| Names of buttons | On the live line and the label, because the person sees that button anyway. The turn's file has the line without the name: "Clicking on example.com" |
| What the person types while the hands are on the page, or after | Nowhere. The listener says that a key was pressed and never which, and gives a field's label and never its value |
| Pages and buttons of the person's after a takeover | At most 12, in memory, until their next turn has been told or the row goes. Addresses without what follows `?` or `#` |
| Errors | The kind of the error and never the page's words. A refusal that quotes a button is left out of the turn's file |
| Anything shaped like a Slack token | Hidden before it leaves the service |

A turn that looked at, read or clicked in a page has read other people's words. The closing line's "after reading" and the marks on a mail draft or a proposal count it like a mail.

### Limits and timeouts

Each limit is inside the next one out, so that the innermost gives up first and says why:

| Who waits | How long | Where |
|---|---|---|
| the service, for one act | 40 s | `ACT_S`, `src/bombadil/browserd/hands.py:64` |
| agentd, for one act of the service | 45 s | `ACT_S`, `src/bombadil/browserd/tools.py:86` |
| agentd, for one whole tool call with a hand to make first | 50 s | `CALL_S`, `src/bombadil/browserd/tools.py:85` |
| os-mcp, for agentd | 55 s | `BROWSER_TIMEOUT`, `src/bombadil/browserd/tools.py:84` |
| Codex, for os-mcp | 120 s | `TOOL_TIMEOUT_SEC`, `src/bombadil/providers.py:623` |

| What ends by itself | After | Why |
|---|---|---|
| A hand nobody asks about | 45 s | agentd died. It asks every 20 s while a hand is out |
| A browser the person has | 30 min | they forgot about it |
| The frame and the pointer in the page | 100 s without a renewal | the service died and cannot take them away any more |
| A watch | 20 s | then it is asked again |

| Size | At most |
|---|---|
| Text typed in one call | 20,000 characters |
| A look, a look with `find`, a read | 16,000, 6,000 and 20,000 characters |
| Links given with a look | 400 |
| One answer to the model | 40,000 characters |
| Hands at a time | 1 |

### When a part is missing

| What fails | What happens |
|---|---|
| The browser service is not running | The tool answers "The browser service is not running." and the turn goes on without the browser |
| The service restarted in the middle of a turn | An open or a look begins a new hand once. Any other call is told "The browser service started again. Look at the page again." |
| The service died with the frame on a page | The frame takes itself away after 100 s at the latest |
| agentd died or restarted | The hand ends after 45 s and the page is clean. When agentd is stopped in the ordinary way it says so first, within 0.3 s |
| Chromium is not installed | "The browser is not installed on this computer." |
| The person closed the page | It is theirs: "The page your hands were on is closed", and the turn ends with "Say continue when I should open it again." |
| An answer takes too long | "The browser did not answer in time. It may have done that, so look at the page again before going on." It is never tried again by itself, because a click made twice can matter |
| Something lies over the button | Nothing is pressed: "Something else on the page covers that." |
| The guard's table is missing or broken | Every button is the person's |
| No Hyprland | The page's own numbers say whether the mouse moved |
| A Slack setup is walking its pages | "Slack is being connected in the browser just now, so the hands stay off it." |
| The bar lost agentd | The row goes. It comes back with the greeting if it still holds |

## Interfaces other pieces depend on

The fields of every op, the act answer, the state and the codes are in [CONNECT.md](../CONNECT.md#the-browser-hands), which owns them.

| Name | Kind | What it is |
|---|---|---|
| `browser_open(url)`, `browser_look(find?)`, `browser_click(ref)`, `browser_type(ref, text, add?, enter?)`, `browser_key(key)`, `browser_scroll(to, ref?)`, `browser_read(start?)`, `browser_hand_over(why)` | os-mcp tools | `register`, `src/bombadil/browserd/tools.py:204`. They have no function that takes a script, a selector or a coordinate |
| `browser-tool`, `browser-result` | messages on agentd's socket | os-mcp to agentd and back (`_browser_tool`, `src/bombadil/agentd.py:2147`). Accepted only for the turn that runs |
| `wheel` | message | agentd to every client: `{"type": "wheel", "on", "line", "host"}` at every change, and in the greeting while it is on. A client sends `{"type": "wheel", "op": "done"}`, which counts only from the person |
| `hands_begin`, `hands_open`, `hands_look`, `hands_click`, `hands_type`, `hands_key`, `hands_scroll`, `hands_read`, `hands_over`, `hands_watch`, `hands_end` | ops on `browserd.sock` | `ARGS`, `src/bombadil/browserd/hands.py:107`. Refused to a process inside a turn |
| `continue` | a prompt | an ordinary turn. The row's button sends that word and nothing else |
| `share/bombadil/leaving.toml` | table | the guard. Its path comes from `paths.leaving_table` (`src/bombadil/paths.py:162`), with no environment variable on purpose: the agent could set one |
| `BOMBADIL_REDUCE_MOTION` | environment, agentd | no glide and no fade |
| `BOMBADIL_DEVTOOLS_PORT` | environment, the service | the port of the panel's Chromium |
| `BOMBADIL_BAR_INJECT` | environment, the bar | lets `desk inject` show a `wheel` message in a test. Without it an injected one is dropped, so that nothing but agentd says who has the browser |

"send it" while the pointer waits on a button does not open the Mail window and does not press. It answers "Sending is yours. It's under the pointer." (`SEND_LINE`, `src/bombadil/launcher.py:142`).

## Where state lives

All of it is in memory. Nothing of this piece is written to disk except the turn's file, and that without page words and typed text.

| What | Where | Gone |
|---|---|---|
| The hand: holder, reason, what waits, what the person did | the service (`Hand`) | when it ends, or with the service |
| The turn's side of it, the bracket for the next turn, the addresses typed and seen | agentd (`Broker`, `Talk`) | with the conversation, or with agentd |
| The row | the bar (`PillState.wheel`), always as agentd last said | on `on: false`, Done, or a lost socket |
| The listener and the overlay | the page, in a world of their own | when the hand ends, the page is left, or after 100 s |
| Cookies and sign-ins | the panel's own Chromium profile | not this piece's: see [browser and sign-in](browser-and-signin.md#where-state-lives) |

The service is the user unit `bombadil-browserd.service` ([session services](session-services.md)).

## Principles it keeps

- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): no press, no Enter and no typing goes out before the guard was asked (`_judge`, `src/bombadil/browserd/hands.py:946`), and a press is judged again with nothing between the answer and the input (`_press`, `src/bombadil/browserd/hands.py:1162`). The trap is a new act that presses something by another way, such as submitting a form by script. An act that skips the guard is a send tool under another name.
- [The person is a passenger](../principles.md#the-person-is-a-passenger): every act is shown before it happens, and the glide is there to give the eye time and not for looks. The trap is making it faster by leaving the pointer out.
- [Colour says who](../principles.md#colour-says-who): orange is the machine. The frame goes the moment the browser is the person's. The trap is an orange mark that stays on a page the person holds; only the pointer on a button they still have to press may.
- [Quiet at rest](../principles.md#quiet-at-rest): the frame does not move and the mouse is not polled, so a page the hands rest on costs no drawing and no wake-ups beyond one question every 20 s.
- [Degrade and recover](../principles.md#degrade-and-recover): each side can die alone and the page is clean within 100 s. The trap is a mark on the page that only its maker can take away.
- [Something true in 200 ms](../principles.md#something-true-in-200-ms): the line comes from what the hand is doing, not from what the model asked for, so it never says "Clicking" while nothing is.

## Extending it

**A site or a word for the guard.** [Add a site](#add-a-site). No code.

**A new act** (hover, drag, go back):

1. Write it as a method of `Hand` beside `click` (`src/bombadil/browserd/hands.py:1138`), run through `act`, which gives it the lock, the time limit and the cancel on takeover. Say what it is doing with `_do` before anything moves, so that the line and the label are true.
2. Ask the guard with `_judge` before it, and again right before the input goes out. If it can press, it goes through `_press` or `_key`.
3. Send input only through `HandTab`'s marked functions (`hover`, `press`, `wheel`, `key`). Input without the mark takes the browser away from the machine in the middle of its own act.
4. Add the op to `ARGS` in `src/bombadil/browserd/hands.py:107` and an `_op_` function that checks each argument. The service refuses arguments it does not know.
5. Add it to `OPS`, `TOOLS`, `DID` and `doing_line` in `src/bombadil/browserd/tools.py`, register the tool there, and give the narrator its words (`src/bombadil/narrate.py:897`).
6. If its input or its answer holds typed text or page words, make sure `kept_input` or `NOT_KEPT` covers it.
7. Tests: the act in `tests/test_hands_chromium.py`, the tool in `tests/test_browser_tools.py`, the count of tools in `tests/test_mcp_server.py`. Then the op table in [CONNECT.md](../CONNECT.md#the-browser-hands).

**A script in the page.** Add a fixed function to `CALLS` or `ON` in `src/bombadil/browserd/handpage.py`. What a caller sends reaches it as one JSON literal. Never build a script out of a caller's words, and never add an op that takes a script: it would be a way past every rule on this page.

**A new reason to hand over.** Add it to `WHYS` in the guard, and to `HANDED`, `FIRST` and `LEFT` in `src/bombadil/browserd/tools.py`, where the sentence for the model and the closing line are.

**Another caller than agentd.** Do not. The turn, the takeover and what was read are known only there.

## Tests

| File | Cases | What it covers |
|---|---|---|
| `tests/test_hands.py` | 45 | One act at a time, takeover and end in the middle of an act, moves and the compositor, the lease, tabs, what is told about the person, the arguments of each op, who may ask; on a stage without a browser |
| `tests/test_hands_chromium.py` | 103 | The same in a real headless Chromium: the mark, the listener in every frame, the overlay, covered buttons, frames from other sites, dialogs, uploads, typing in editors. Skipped without Chromium |
| `tests/test_leaving.py` | 1307 | The guard: names, languages, sites, links, dialogs, Enter, boxes, broken tables |
| `tests/test_browser_tools.py` | 121 | The tools and the broker against a stand-in for the service: refusals, rule 5, what the model is told, what is kept |
| `tests/test_agentd_browser.py` | 35 | agentd: whose turn it is, Done and Stop, the row, the turn's file without page words |
| `tests/test_wheel_qml.py` | 42 | The row in the bar. Needs PySide6 |
| `tests/test_smoke_hands.py` | 3 | The VM smoke test's own lines for the hands, run against the real service and a headless Chromium, with a stand-in for Hyprland. Skipped without Chromium |

`tests/browserd_stub.py` and `tests/browserd_fakes/` (`hands_stage.py`, `chromium.py`, `fake_cdp.py`) are what they stand on. `tests/test_mcp_server.py`, `tests/test_narrate.py`, `tests/test_providers.py` and `tests/test_tip_truth.py` have a few cases each.

```sh
python3 -m pytest tests/test_hands.py tests/test_browser_tools.py tests/test_agentd_browser.py
python3 -m pytest tests/test_leaving.py
python3 -m pytest tests/test_hands_chromium.py     # needs Chromium, takes some minutes
```

The VM smoke test (`packaging/bombadil/root/usr/bin/bombadil-smoke`, [VM testing](../contributing/vm-testing.md)) has ten checks named `hands-*`: open a page, click, leave the person's mouse alone, stop at Send, lose the browser to the mouse, stay off, end. It is the only test where the hands meet the real panel and the real compositor. It has not yet been run on an image with these checks in it.

## Known gaps

**Not built** (designed in the briefs):

- Uploading, dropping and pasting files. A file box hands the browser over.
- The card that shows a change to a shared document before it goes in, and the Teams card whose Send releases a message. Both are the person's typing until then.
- Reading in a tab that is not shown, and playing a browser turn back.
- Hovering on its own. The pointer passes over a thing only on the way to clicking it, so a menu that opens under a resting mouse, and has nothing to click, stays shut.

**Not yet checked:**

- A real Hyprland session with the real panel: whether the slide-in stays inside the 1.2 s, and the mouse as `j/cursorpos` gives it. Everything was run headless, or in sway.
- The names of buttons on live sites, and all languages but English by somebody who speaks them. The names marked `(docs)` in the table are from the sites' help pages, read in 2026-12.
- A turn with a live Claude or Codex, and whether Codex honours `tool_timeout_sec`.
- A touchscreen, a touchpad and the distribution's own build of Chromium.

**Known limits:**

- The guard believes a page's own names for its buttons, and the agent's shell can reach the debugging port ([security model](../security-model.md)).
- A takeover can be read where there was none: a page that goes back or changes its address by itself more than 3 s after an act looks like the person did it. That costs a "continue".
- What the person does in a tab they open themselves is not heard, so the next turn is not told about it.
- A request made by a frame from another site is not waited for. The answer may come before that frame has finished.
- A look at a page of 20,000 elements took 2.2 s on the build machine.
- A button that waits keeps its row, its frame and its pointer until the person does something, however long that is.
- The hands close no tabs, so a long day leaves some behind.
- The row covers 360 by 38 px at the foot of the page while it is up, also over a window in full screen.
- When the bar grows under a mouse that does not move, a press can miss the row until the mouse moves a little. This was so before for other rows.
- `scripts/dev-session.sh` starts no browser service, so there the tools answer "The browser service is not running."
