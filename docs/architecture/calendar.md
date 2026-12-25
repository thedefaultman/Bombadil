# Today and the calendar

> **Status:** Partly shipped
> **Code:** `src/bombadil/connect/ics.py`, `src/bombadil/connect/caldriver.py`, `src/bombadil/connect/calstore.py`, `src/bombadil/connect/calendar_setup.py`, `src/bombadil/connect/service.py`, `src/bombadil/connect/protocol.py`, `src/bombadil/connect/driver.py`, `src/bombadil/connect/fake.py`, `src/bombadil/connect/tools.py`, `src/bombadil/connect/watch.py`, `src/bombadil/connect/cardmake.py`, `src/bombadil/agenda.py`, `src/bombadil/today.py`, `src/bombadil/calls.py`, `src/bombadil/agentd.py`, `src/bombadil/launcher.py`, `src/bombadil/greet.py`, `src/bombadil/greet_sources.py`, `src/bombadil/voice.py`, `src/bombadil/cards.py`, `src/bombadil/browser.py`, `src/bombadil/browserd/service.py`, `shell/ListFace.qml`, `shell/CardHost.qml`, `share/voice/lines.toml`, `share/skills/bombadil-connect/SKILL.md`, `share/hypr/bombadil.lua`, `packaging/bombadil/root/usr/lib/systemd/system/bombadil-connect.service`, `tests/connect_fakes/fake_calendar.py`, `tests/browserd_fakes/calendar_pages.py`, `tests/fixtures/calendar/`
> **Design:** [Bombadil at work, piece 3](../design/everyday-work-brief.md#3-today-and-meetings-on-time)
> **Verified:** 2026-12-25 against the branch of this pull request: the code behind each claim below was read there. These test files were run and passed: `tests/test_ics.py`, `tests/test_connect_calendar.py`, `tests/test_calendar_setup.py` (its real pages in a headless Chromium, none skipped), `tests/test_calls.py`, `tests/test_today.py`, `tests/test_today_qml.py`, `tests/test_agenda.py`, `tests/test_connect_e2e.py`, `tests/test_agentd_connect.py`, `tests/test_connect_tools.py`, `tests/test_connect_watch.py`, `tests/test_launcher.py`, `tests/test_cards.py`, `tests/test_cardmake.py`, `tests/test_hypr.py` and `tests/test_browser.py`. Nothing was run against a real account, a real call service, a running Hyprland or the unit under systemd ([known gaps](#known-gaps))

A calendar is connected once, by its private link, and from then on the machine keeps a copy of the weeks ahead. The
word `today` draws the day from that copy, with no model and no network, and a meeting with a call has Join on its
row. The piece exists because the day is what a person asks for most often, and an answer that waits for a web page or
a model is too slow and too often absent. The link is a key, so it stays with the other keys in
[the connection service](connect.md), and nothing here can change a calendar.

[docs/CALENDAR.md](../CALENDAR.md) is the contract the comments in the code point to. It has every state, sentence,
field and limit. This page says how the parts work together and how to add to them.

## What is built and what is designed

| Part | Status | Where |
|---|---|---|
| The copy: a calendar's private link, a look every 15 minutes, `calendar.db` | Shipped, never run against a real account | `connect/caldriver.py`, `connect/ics.py`, `connect/calstore.py`, `connect/service.py` |
| Connecting: the walk through Google's or Outlook's settings, a copied link, a link typed into the pill | Shipped, never run against the real pages | `connect/calendar_setup.py`, `agenda.py`, `agentd.py` (`_calendar_link`) |
| The word `today` and the day's card | Shipped | `launcher.py`, `agenda.py`, `today.py`, `ListFace.qml` |
| Join: the call in a window of its own, the pointer on its button | Shipped, never run against a real call | `calls.py`, `browser.py`, `share/hypr/bombadil.lua` |
| The agent's read-only `calendar` tool | Shipped | `connect/tools.py` |
| The first meeting and what is due in the welcome line | Shipped | `today.py` (`facts`), `greet_sources.py`, [voice](voice.md) |
| The line before each meeting | Designed. The code that works out when and what is written and tested, and nothing fires it | `agenda.py` (`plan`, `meeting`), `today.py` (`meeting_times`, `meeting_due`, `meeting_line`) |
| A hidden calendar read live into the card, a guest's far time zone, the "1 new" count while the screen is shared, turning off the calendar's own reminder, what a routine did in the welcome line, walks for iCloud, Canvas and Moodle | Designed | [the brief](../design/everyday-work-brief.md#3-today-and-meetings-on-time), and [what is not built](../CALENDAR.md#not-built-yet) |

## How it works

### From a link to the card

```mermaid
flowchart TB
    PAGE["settings page<br/>in the browser panel"]
    BD["bombadil-browserd"]
    TYPED["clipboard, or typed<br/>into the pill"]
    AG["agentd: agenda.py"]
    SV["bombadil-connect:<br/>caldriver.py"]
    CAL[("the calendar's<br/>own server")]
    RD["child process:<br/>ics.py"]
    DB[("calendar.db")]
    TD["today.py"]
    BAR["bar: ListFace.qml"]
    CALL["calls.py: the call's<br/>own window"]
    PAGE -->|"take, by its shape"| BD
    BD -->|"store_secret"| SV
    TYPED --> AG
    AG -->|"store_secret"| SV
    CAL -->|"https, every 15 minutes"| SV
    SV -->|"the file"| RD
    RD -->|"events"| SV
    SV -->|"cleaned"| DB
    DB -->|"op events"| AG
    AG -->|"events, time, zone"| TD
    TD -->|"list card"| BAR
    BAR -->|"Join"| AG
    AG --> CALL
```

1. **The link reaches the store.** In the walk (`calendar_setup.run_setup`) the person presses their way to the link
   and the browser service's `take` hands it to `store_secret`, so neither agentd nor the model sees it. A link that
   was copied is read from the clipboard when the person presses Use it, and one that was typed into the pill is
   caught in agentd's `prompt` handler before the words are matched, logged or queued. Those two pass through agentd
   (`Agenda.take_link`) and are let go.
2. **The driver looks.** `CalendarDriver` fetches the file with `httpx`, over `https` and never past 20 MB. It
   compares it with the last one by a digest that leaves out Google's `DTSTAMP` lines, and stops there when nothing
   changed.
3. **A child reads the file.** `python -m bombadil.connect.ics` gets the file on stdin and answers with the events of
   the window in one line of JSON. The service's own loop also carries Slack and holds the keys, so it never parses
   what somebody else wrote. The child limits its own time and memory, runs behind everything else, and is the one the
   kernel takes when memory runs out.
4. **The service keeps the copy.** Every event goes through `protocol.clean_event`, and `CalStore.replace` puts the
   calendar's events in place of the old ones in one transaction. It compares first, and when nothing is different it
   writes no event. The push `calendar` goes out when something is, or when somebody waits to hear how old the copy is
   now ([ops and pushes](../CALENDAR.md#ops-and-pushes)). The cleaning and the database each run on a thread beside
   the loop, since one calendar can be 30 MB of words, and the driver waits until its copy is kept.
5. **`today` answers from the copy.** `Agenda.show` asks the op `events` for four days, with `fresh`, so the service
   answers at once and looks again behind the answer. `today.day_card` makes the card and `today.day_line` the words
   beside it. Both are given the time and the zone, which is why a test can stand at 08:55 on any day.
6. **An open card stays true.** `Agenda` holds one timer, and only while the card is open. It asks the wall clock at
   least once a minute, because a timer stands still while the machine sleeps, and redraws at the next moment at which
   something on the card changes (`today.next_change`) and at midnight. A `calendar` push, or a change of a calendar's
   connection, redraws the card if it is open, and several within 0.3 seconds are one look.
7. **Join opens the call.** `Agenda.join` asks for the event again, `calls.open_call` opens it in
   [a window of its own](browser-and-signin.md#a-call-in-a-window-of-its-own) or brings that window back, and
   `calls.point_at_join` puts the pointer on the call's own button. It is given the tabs there were before
   (`calls.open_tabs`), so that an older tab at the same address is not taken for the call. The person presses the
   button.

### The states of a calendar

```mermaid
stateDiagram-v2
    [*] --> setup: add_connection
    setup --> ok: a look worked
    setup --> error: the link does not work
    setup --> blocked: only the page is stored
    ok --> error: the link stopped working
    error --> ok: a later look worked
    error --> setup: another link is stored
    error --> blocked: the page is stored
    blocked --> setup: a link is stored
```

Disconnect ends it from every state. Three things about these states are easy to get wrong:

- **`setup` means two things.** With `steps` it waits for the person. Without, it has its link and has not been read
  yet, for example because the network is down. `watch.unfinished` tells them apart, so that `connect calendar` picks
  up the first and never puts a second link into the other.
- **Offline is not `error`.** The state stays `ok`, the copy keeps its events, and the card and the note say how old
  it is. `error` is only for what stays wrong until the person or the calendar changes it (`caldriver.FAULTS`).
- **`blocked` holds no events.** The connection is the address of the calendar's own page. `today` opens that page
  when it is the only calendar, and gives it a row that opens it when there are others.

The notes that go with each state are in [the contract](../CALENDAR.md#the-connection), and how long a failed look
waits is in [the look](../CALENDAR.md#the-look).

### The rows of a day

`today.events_of` picks what touches the day, from one midnight to the next in the person's zone, and folds a meeting
that is in two calendars into one row. `_line` gives each event its state, `_sub` the quieter line under it, `_free`
adds the free stretches, `_about` gives a calendar that hides its link or has stopped a row of its own, and `_fit`
cuts the day to 12 rows and counts what is still to come. `_sure` is asked before a day is called empty: every copy
has to have been read and to go that far. `_next_call` picks the one Join that is orange. `ListFace.qml` draws a list
card with `layout` "day" with the time first in each row, and `CardHost.qml` makes that card as wide as a message
card. The rules, one by one, are in [the day](../CALENDAR.md#the-day).

## Interfaces other pieces depend on

| Name | Kind | What it is |
|---|---|---|
| `events`, `event` | ops of `connect.sock` | [The copy's two ops](../CALENDAR.md#ops-and-pushes), for any peer |
| `calendar` | push of `connect.sock` | The events of a connection changed, were read for the first time or went away |
| `calendar:c<N>`, `calendar:c<N>/<16 hex>` | ids | A connection, and one occurrence of an event |
| `link`, `page` | secrets of `store_secret` | [What a calendar connection takes](../CALENDAR.md#the-connection) |
| `calendar(from?, to?, ref?)` | os-mcp tool | [The agent's tool](../CALENDAR.md#the-agents-tool), registered by `connect/tools.py` |
| `today`, `my day`, `calendar`, `connect calendar` and their kin | launcher words | [The word](../CALENDAR.md#the-word); `launcher.CONNECT_VIEWS`, `CALENDAR_WORDS` |
| `list:today` | card id | A `list` card with `source` "calendar", `layout` "day" and `foot` |
| `join` on `list:today`, `connect` on the row `add:calendar` | `card_action` words | Open the call of the row's event; ask which calendar to connect |
| `calendar` | `source` of a notice | Which calendar to connect, the copied link, what became of it |
| `Agenda.show(day)`, `Agenda.facts(hours)` | Python, in agentd | Draw a day's card; the facts of the welcome line, without those that name an hour when `hours` is False |
| `today.day_card`, `day_line`, `day_text`, `event_text`, `facts` | Python | A day as a card, a line, words for the model and facts |
| `calls.call_of`, `find_call`, `open_tabs`, `open_call`, `point_at_join` | Python | Which address is a call, and opening one |
| `BOMBADIL_CONNECT_FAKE_CALENDAR` | environment variable | With `BOMBADIL_CONNECT_ENGINE=fake`, `1` starts the store with one calendar called Work and a day made up around the present time |

## Interfaces it adds (designed)

| Name | What it will be |
|---|---|
| `Agenda.schedule` | A callable that takes the times at which a meeting line is owed and has something fire them. It is None, so `Agenda.plan` returns at once |
| `Agenda.meeting(due, late)` | What a time that has come will call: it asks the copy which meeting is owed a line and posts the notice with Join and Brief me |

## Where state lives

| What | Where | Notes |
|---|---|---|
| The private link, or the page of a hidden calendar | `connect.db` ([connect](connect.md#where-state-lives)) | In the clear, as every key there |
| The copy | `calendar.db` beside it: `/var/lib/bombadil-connect/calendar.db` (`BOMBADIL_CONNECT_STATE`) | SQLite in WAL mode, 0600, schema version 1: `calendars` and `events`. A file that is damaged or of another version is deleted and made again. With trouble around the file, such as a full disk, it is left for the next start and the copy is in memory until then. What is deleted is written over, and Disconnect empties the write-ahead log too (`CalStore.forget`), or deletes the whole file when that fails |
| The last file's digest, the time of the last try, the trouble in the way | The driver's memory | Gone at a restart, so every start is one look |
| The day the open card is of and whether it is today's, its one timer, the notice of a calendar not read yet | `Agenda` in agentd's memory | Dies with agentd. agentd's log keeps "Showed the day." and no title |

There is no file of the person's, no user timer and no key in agentd. The service is `bombadil-connect.service`, whose
memory limit and `OOMPolicy=continue` are described in [the units and the image](connect.md#the-units-and-the-image).

## Principles it keeps

- [Something true in 200 ms](../principles.md#something-true-in-200-ms): `today` answers from the copy and looks again
  behind the answer. The trap is to wait for the look, which is up to 30 seconds of somebody's server.
- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): joining a call puts the
  person in front of others, so Join opens the page and points, and the last press is theirs. The trap is a pointer
  that presses because the button was found.
- [Nothing runs unseen](../principles.md#nothing-runs-unseen): a calendar is looked at all day, so each one is a row
  in Connected here with what it reads, how it is and Disconnect. The trap is a second place that fetches, such as a
  timer of the person's, which no row would show.
- [Degrade and recover](../principles.md#degrade-and-recover): a copy that cannot be renewed is kept and its age is
  said, and one broken event costs only itself. The trap is a full day that looks free: a copy cleared when a look
  fails, or "Nothing on your calendar" said of a calendar nobody could read.
- [Quiet at rest](../principles.md#quiet-at-rest): there is one timer while the card is open and none when it is not,
  and a look that finds nothing new writes no event. The trap is a card that is drawn every minute to keep "now, until
  10:50" honest: the timer only asks the clock.

A rule of this piece comes before all of these: a private link, and the calendar's id inside it, stand in no sentence,
log line, exception or card. `httpx` would write every address it asks for at the level "info", so the driver turns
that off.

## Extending it

### Another provider's settings page

1. Write a class in `src/bombadil/connect/calendar_setup.py` beside `_Google` and `_Outlook`: `site` and `settings`
   (which pages count), `link` (the shape of the private link, bounded so that it takes no longer than the text is
   long), `address()`, `day()`, `step(text)` and the sentences. `Step.hidden` is how long a page has to stay as it is
   before its link counts as hidden. `_CalendarSetup` has the waiting, the pointer, Cancel and the end.
2. Add it to `calendar_setup.PROVIDERS` and `agenda.PROVIDERS`, and its words to `launcher.CALENDAR_WORDS`. That is
   enough for `connect <its name>`. A notice has at most three chips (`notices.MAX_ACTIONS`), and Google, Outlook and
   Another fill the one in `Agenda.choose`, so a fourth needs another way to choose.
3. Make sure the driver knows whose it is: `caldriver._HOSTS` and `NAMES`, and `protocol.PROVIDERS`.
4. Make sure `calendar_setup.private_link` finds the link in what is typed into the pill (`_FILE_PATH`, `_KEY`), and
   does not find the address the service gives to everybody.
5. Have the browser service hide the key in that link's shape, so that `read` and `tabs` never give it out:
   `_LINK_KEY` in `src/bombadil/browserd/service.py`.
6. Add an imitation of the page to `tests/browserd_fakes/calendar_pages.py`, with the link hidden and with it
   connected already, and test the walk in `tests/test_calendar_setup.py`. Say in the docstring what was checked
   against the real page.

### Another call service

1. Add its host and the paths that open a meeting to `calls._KNOWN` and its name to `calls.TITLES`. Match the whole
   host, and no path that sends its reader on to another address. The address in an invitation is somebody else's, and
   Join opens it with the person's own sign-ins.
2. Add the words on its join button to `calls._BUTTONS`, the one that joins first. If the service takes a call on to
   another host, add that to `calls._MOVES_TO`, or the pointer keeps away from the page.
3. If its calendars put the address in a property of their own, or a block about joining under the notes, teach
   `src/bombadil/connect/ics.py` both (`_CONFERENCE`; `_JOINING` and `_ABOUT_JOINING` for `_without_block`), with a
   file in `tests/fixtures/calendar/`.
4. Add it to the row `call` of [An event](../CALENDAR.md#an-event) and in `EVENT_KEYS` of
   `src/bombadil/connect/driver.py`. The window rule in `share/hypr/bombadil.lua` needs no change: it is for every
   window of one page.
5. Tests: `tests/test_calls.py`, and `tests/test_ics.py` for the file.

### Another field of an event

1. Add the key to `EVENT_KEYS` in `src/bombadil/connect/driver.py`. `tests/test_ics.py` and
   `tests/test_connect_calendar.py` hold the reader, `clean_event` and the ops to exactly those keys, so they fail
   until the next two steps are done.
2. Read it in `_Reader.facts` in `src/bombadil/connect/ics.py`, and add the property's name to `_WHAT`, or the line is
   never looked at. An occurrence that was moved or changed has its own entry.
3. Clean and cut it in `protocol.clean_event`. This is the only check between a stranger's invitation and the screen.
4. `calstore.py` keeps an event as JSON, so its tables stay as they are. The copy has the new field after the first
   look of the new service.
5. Show it: a part in `today._sub` for the card, a line in `today._details` for the tool. Then add its row to
   [An event](../CALENDAR.md#an-event).

### Another place that shows the day

1. Ask through `Agenda` in agentd, or with the op `events` from another process of the person's. Do not read
   `calendar.db`: only the service's user can open it, and it says nothing of a calendar's state.
2. Write what it shows as a function of `(events, calendars, now, tz)` in `today.py`, on top of `events_of`, which
   already knows midnight, all-day dates and a meeting that is in two calendars. Read the machine's zone again first
   (`greet.read_zone`): a process keeps the one it started with.
3. Say how old the copy is where it is shown, ask `today.unread` and `_sure` before calling a day empty, and say what
   `today` says when nothing is connected.
4. If it stays on the screen, redraw it on the push `calendar` (`Agenda.push`) and at `today.next_change`, and only
   while it can be seen.
5. If it leaves the machine or the person's own screen, treat every title as somebody else's words, and remember that
   a day is private. Tests: `tests/test_today.py` and `tests/test_agenda.py`.

## Tests

| Layer | Files | Needs |
|---|---|---|
| The reader: one rule at a time, the services' files, files made to hurt | `tests/test_ics.py`, with `tests/fixtures/calendar/` | nothing more |
| The driver, the copy and the ops | `tests/test_connect_calendar.py`, with `tests/connect_fakes/fake_calendar.py` | `httpx` |
| The walk, and telling a private link from other text | `tests/test_calendar_setup.py`, with `tests/browserd_fakes/calendar_pages.py` | The tests against pages in a real headless Chromium skip without one |
| The day, as the card, the line, the facts and the tool's words | `tests/test_today.py` | nothing more |
| The card as it is drawn | `tests/test_today_qml.py`, `tests/test_cards.py` | PySide6 for the first |
| The word, Join, connecting, the redraw | `tests/test_agenda.py`, `tests/test_agentd_connect.py`, `tests/test_launcher.py` | nothing more |
| Calls: which links, the window, the pointer | `tests/test_calls.py`, `tests/test_browser.py`, `tests/test_hypr.py` | nothing more |
| The agent's tool | `tests/test_connect_tools.py`, `tests/test_mcp_server.py` | nothing more |
| From a pasted link to the card and the call, with the real service and agentd | `tests/test_connect_e2e.py` | nothing more |

```sh
pytest tests/test_ics.py tests/test_connect_calendar.py tests/test_calendar_setup.py \
       tests/test_today.py tests/test_today_qml.py tests/test_agenda.py tests/test_calls.py
```

To see a day without an account, run the desktop on the sample engine with its sample calendar (`FakeCalendar` in
`src/bombadil/connect/fake.py`: a meeting that is on, a call in five minutes, a clash, something due tonight), and
type `today`:

```sh
BOMBADIL_CONNECT_ENGINE=fake BOMBADIL_CONNECT_FAKE_CALENDAR=1 scripts/dev-session.sh
```

[Development](../contributing/development.md#run-the-tests) says what each layer of tests proves.

## Known gaps

- **No real calendar has been read through a private link**, and the walk was never seen on Google's or Microsoft's
  own pages. What was tried and what was not is in
  [the contract](../CALENDAR.md#what-nobody-has-checked-against-the-real-services)
  (`src/bombadil/connect/calendar_setup.py` and `src/bombadil/calls.py` say so in their docstrings).
- **No meeting is announced.** `Agenda.schedule` is None and nothing in `src/bombadil/agentd.py` sets it.
- **Only a Google link says who the person is** (`caldriver.google_id`, `is_person`). In other calendars a declined
  meeting stays on the card and the person is listed among the guests (`src/bombadil/connect/ics.py`,
  `_Reader.facts`).
- **A hidden calendar is only a row with its page.** What is on it is not in the day, the clashes, the free stretches
  or the agent's answer, and only one hidden calendar of a service can be connected, because they share one page
  (`today._about`, `src/bombadil/connect/calendar_setup.py`, `_Google.day`).
- **Words of Moodle, Google and Outlook are known in English only.** In another language "Quiz 1 opens" is marked as
  due (`src/bombadil/connect/ics.py`, `_OPENS`), and the walk cannot say what to press, though it still finds the link
  by its shape.
- **Status words are known in English only.** A link that gives busy times in another language is read as events with
  those words as titles, and its note does not say so (`src/bombadil/connect/ics.py`).
- **Disconnect does not revoke the link.** It deletes the link and the copy here. The address goes on working until
  the person resets it at Google or unpublishes it at Outlook, and no sentence says so
  (`src/bombadil/connect/service.py`, `_op_remove_connection`).
- **A copied link stays in the clipboard** after Use it: `calendar_setup.read_clipboard` reads and does not clear, and
  any program of the person's, the agent's shell included, can read the clipboard.
- **A public file with a random name is taken for a private link** when it is typed into the pill, and is then
  connected and not sent to the agent (`src/bombadil/connect/calendar_setup.py`, `_random`). It is the safer of the
  two mistakes.
- **A second calendar has no button.** Connected here offers one only while there is none, so the second is connected
  by typing `connect calendar` (`src/bombadil/connect/cardmake.py`, `connected_card`).

## When it ships

The piece is Shipped when the line before a meeting is said by itself and the rest of the
[designed row](#what-is-built-and-what-is-designed) is built or dropped by a decision. Then these change: the Status
and Verified lines above, the two tables that list what is designed, [Not built yet](../CALENDAR.md#not-built-yet) in
the contract, the row in [the roadmap](../roadmap.md), and the status block of
[the brief](../design/everyday-work-brief.md).
