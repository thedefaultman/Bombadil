# Today and the calendar

> **Status:** Partly shipped
> **Code:** `src/bombadil/connect/ics.py`, `src/bombadil/connect/caldriver.py`, `src/bombadil/connect/calstore.py`, `src/bombadil/connect/calendar_setup.py`, `src/bombadil/connect/service.py`, `src/bombadil/connect/protocol.py`, `src/bombadil/connect/driver.py`, `src/bombadil/connect/fake.py`, `src/bombadil/connect/tools.py`, `src/bombadil/connect/watch.py`, `src/bombadil/connect/cardmake.py`, `src/bombadil/agenda.py`, `src/bombadil/today.py`, `src/bombadil/calls.py`, `src/bombadil/autopilot.py`, `src/bombadil/standing.py`, `src/bombadil/notices.py`, `src/bombadil/agentd.py`, `src/bombadil/launcher.py`, `src/bombadil/greet.py`, `src/bombadil/greet_sources.py`, `src/bombadil/voice.py`, `src/bombadil/cards.py`, `src/bombadil/browser.py`, `src/bombadil/browserd/service.py`, `shell/ListFace.qml`, `shell/CardHost.qml`, `share/voice/lines.toml`, `share/skills/bombadil-connect/SKILL.md`, `share/hypr/bombadil.lua`, `packaging/bombadil/root/usr/lib/systemd/system/bombadil-connect.service`, `tests/connect_fakes/fake_calendar.py`, `tests/browserd_fakes/calendar_pages.py`, `tests/fixtures/calendar/`
> **Design:** [Bombadil at work, piece 3](../design/everyday-work-brief.md#3-today-and-meetings-on-time)
> **Verified:** 2026-12-25 against the branch of this pull request: the code behind each claim below was read there. These test files were run and passed: `tests/test_ics.py`, `tests/test_connect_calendar.py`, `tests/test_calendar_setup.py` (its real pages in a headless Chromium, none skipped), `tests/test_calls.py`, `tests/test_today.py`, `tests/test_today_qml.py`, `tests/test_agenda.py`, `tests/test_connect_e2e.py`, `tests/test_agentd_connect.py`, `tests/test_connect_tools.py`, `tests/test_connect_watch.py`, `tests/test_launcher.py`, `tests/test_cards.py`, `tests/test_cardmake.py`, `tests/test_hypr.py`, `tests/test_browser.py`, and for the line before a meeting `tests/test_notices.py`, `tests/test_autopilot.py`, `tests/test_standing.py`, `tests/test_pill_qml.py` and `tests/test_notice_qml.py`. In the last one a test on the chips (`test_a_chip_sends_its_notice_and_its_own_id_and_lets_the_keyboard_go`) failed in some runs and passed in others; the rest passed every time. After the last fixes of the same day these were read again in the code: `agenda.py`, the walk and `place`, `quiet` and `hush` in `connect/watch.py`, the end of the walk in `connect/calendar_setup.py`, a link that is given again (`_op_store_secret`, `CalendarDriver.nudge`), the foot in `today.py`, `_connect_word`, `_connect_card` and the private link in `agentd.py`, `_fixed_word` in `launcher.py`, and what the bar does with `asks` and with the keyboard; `tests/test_agenda.py` was run on that code and passed. Nothing was run against a real account, a real call service, a running Hyprland, or the service's unit and the meeting timer under systemd ([known gaps](#known-gaps))

A calendar is connected once, by its private link, and from then on the machine keeps a copy of the weeks ahead. The
word `today` draws the day from that copy, with no model and no network, and a meeting with a call has Join on its
row. A few minutes before a meeting one line above the pill says so, with Join and Brief me. The piece exists because
the day is what a person asks for most often, and an answer that waits for a web page or a model is too slow and too
often absent. The link is a key, so it stays with the other keys in [the connection service](connect.md), and nothing
here can change a calendar.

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
| The line before each meeting, with Join and Brief me | Shipped, never run on an installed machine | `agenda.py` (`plan`, `meeting`), `today.py` (`meeting_times`, `meeting_due`, `meeting_line`), `agentd.py` (`_meeting_due`), [Autopilot](autopilot.md#a-watcher-of-bombadils-own) |
| A hidden calendar read live into the card, a Teams link the file does not carry, a guest's far time zone, the "1 new" count while the screen is shared, turning off the calendar's own reminder, what a routine did in the welcome line, walks for iCloud, Canvas and Moodle | Designed | [the brief](../design/everyday-work-brief.md#3-today-and-meetings-on-time), and [what is not built](../CALENDAR.md#not-built-yet) |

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

1. **The link reaches the store.** In the walk (`calendar_setup.run_setup`) the person presses their way to the link and
   the browser service's `take` hands it to `store_secret`, so neither agentd nor the model sees it. A link that was
   copied is read from the clipboard when the person presses Use it, and one that was typed into the pill is caught in
   agentd's `prompt` handler before the words are matched, logged or queued. Those two pass through agentd
   (`Agenda.take_link`) and are let go. When the store refuses the link because a calendar that does not work has it
   already (`held`), `take_link` removes the connection it had made and waits for that calendar instead. `Says.place`
   finds or makes the connection a link goes into, one at a time under a lock, and passes over one that somebody is busy
   with (`Says.quiet`), so two links never share one. `Agenda._awaited` holds one line for each calendar that was not
   read yet, whichever way its link came, and a digest of a link that passed through here. By that `_is_stored` knows
   that an error is about a later try with a link the service has after all, and puts it away. After the connection
   service was away, `_ask_after` asks what became of each: a calendar that still wants a link has lost it, and its line
   says so (`NOT_STORED`). A link in an app's or a coding session's ask, or in the text of the screen, is caught in the
   `prompt` handler too and goes nowhere (`AgentD._calendar_link`).
2. **The driver looks.** `CalendarDriver` fetches the file with `httpx`, over `https` and never past 20 MB. It
   compares it with the last one by a digest that leaves out Google's `DTSTAMP` lines, and stops there when nothing
   changed. The zone and the day the window begins are in the digest (`caldriver.fingerprint`), so the first look of a
   new day reads the file again and the copy goes one day further.
3. **A child reads the file.** `python -m bombadil.connect.ics` gets the file on stdin and answers with the events of
   the window in one line of JSON, and with `until`, the time up to which they are all there. The service's own loop
   also carries Slack and holds the keys, so it never parses what somebody else wrote. The child limits its own time and
   memory, runs behind everything else, and is the one the kernel takes when memory runs out.
4. **The service keeps the copy.** Every event goes through `protocol.clean_event`, and `CalStore.replace` puts the
   calendar's events in place of the old ones in one transaction. It compares first, and when nothing is different it
   writes no event. The push `calendar` goes out when something is, or when somebody waits to hear how old the copy is
   now ([ops and pushes](../CALENDAR.md#ops-and-pushes)). The cleaning and the database each run on a thread beside
   the loop, since one calendar can be 30 MB of words, and the driver waits until its copy is kept.
5. **`today` answers from the copy.** `Agenda.show` asks the op `events` for four days, with `fresh`, so the service
   answers at once and looks again behind the answer. `today.day_card` makes the card and `today.day_line` the words
   beside it. Both are given the time and the zone, which is why a test can stand at 08:55 on any day. With no calendar
   connected `Agenda.choose` posts the question which one as a notice, and the `local` event that answers the word
   carries `asks`, the id of that notice (`Agenda.asks`, `AgentD._connect_word`). The bar then gives the notice the line
   at once (`PillState.qml`, the case `local`), where the words of the answer would stand in front of it for 5 seconds.
6. **An open card stays true.** `Agenda` holds one timer, and only while the card is open. It asks the wall clock at
   least once a minute, because a timer stands still while the machine sleeps, and redraws at the next moment at which
   something on the card changes (`today.next_change`) and at midnight. A `calendar` push, or a change of a calendar's
   connection, redraws the card if it is open, and several within 0.3 seconds are one look. So does a wall clock that
   moved by more than a minute against the machine's own, which is a clock that was set or a machine that slept: agentd
   compares the two every 3 seconds (`AgentD._clock_moved`) and calls `Agenda.joined`. A card that is drawn again is
   sent with `refresh`, so a bar that has put it away leaves it away. When another card was opened while the copy was
   asked, `AgentD._connect_card` drops the redraw, so agentd and the bar go on agreeing which card is open.
7. **Join opens the call.** `Agenda.join` asks for the event again, `calls.open_call` opens it in
   [a window of its own](browser-and-signin.md#a-call-in-a-window-of-its-own) or brings that window back, and
   `calls.point_at_join` puts the pointer on the call's own button. It is given the tabs there were before
   (`calls.open_tabs`), so that an older tab at the same address is not taken for the call. The person presses the
   button.

### The line before a meeting

`Agenda` knows which meetings are owed a line, and [Autopilot](autopilot.md) knows how to wait. So the line is a watcher
of Autopilot's own, `meetings`, declared once in `agentd.py` (`Autopilot.own`), and there is no second scheduler. What
the person sees is in [the contract](../CALENDAR.md#the-line-before-a-meeting).

```mermaid
sequenceDiagram
    participant C as bombadil-connect
    participant A as agentd: agenda.py
    participant P as agentd: autopilot.py
    participant S as systemd --user
    participant N as the pill
    C->>A: push "calendar", or the service answers
    A->>C: events, as far as the copy goes
    A->>P: schedule(times)
    P->>S: one timer, the nearest 64 times
    S->>S: a time comes, "bombadil autopilot fire" leaves the mark "due"
    S->>P: standing-fire
    P->>A: _meeting_due, then meeting(due, late)
    A->>C: events, what is owed now?
    A->>N: notice: in 5 min, Join, Brief me
    loop each minute while the line is up
        A->>N: the same notice, reworded
    end
```

1. **Working out the times.** `Agenda.plan` asks the copy for the 45 days it has (`today.HORIZON`) and
   `today.meeting_times` gives the time of each line. It runs when a calendar pushes that it changed, when the
   connection service answers (at agentd's start and each time it is back, `connect.watch.Watch(joined=...)`), when the
   clock was set or the machine woke, after each line, and when a notice that goes leaves room for a line that waits.
   When the service cannot be asked, what was planned stands, and `_ask_again` plans anew after 15 seconds, at most four
   times (`AGAIN_SECONDS`, `TRIES`). It does the same when `schedule` fails because systemd did not take the times. One
   retry waits at a time (`_retry`), and a newer reason to plan takes its place.
2. **Waiting.** `Autopilot.schedule` writes the times into `bombadil-watch-meetings.timer`, the nearest 64
   (`standing.MAX_TIMES`). The same times again write nothing once systemd has them, and a paused watcher gets the new
   ones and is not started. Nothing polls. With no meeting ahead there is no row, unless the watcher is paused.
3. **Coming due.** The unit runs `bombadil autopilot fire`, which leaves the mark `due` in the watcher's folder and
   pokes agentd with `standing-fire`. A mark that was left while agentd was away is read when it starts. The watcher
   is declared with `late=True`, so a time that went by with the lid closed is brought too.
4. **Asking again.** `Agenda.meeting` does not look at which time it was called for. It asks the copy what is owed now
   (`today.meeting_due`), and says each one that was not said. So a timer that was set days ago announces nothing that
   was moved or called off since. A time that is more than 65 minutes old asks nothing, because no line can be owed for
   it. A line that is owed when the times are worked out goes the same way: `plan` puts a time 3 seconds ahead in
   front of the others (`MEETING_SOON`). A time that came is used up, so when the service does not answer here
   `_ask_again` is what brings the line.
5. **Saying it.** The line is a notice of `source` "calendar" with `keep` and the tone `ask`, which is what lets it go
   before a warning that was read (`_ordered` in `shell/PillState.qml`). A meeting is known by the end of its `ref` and
   its start (`agenda._key`), so it is said once, one that is in two calendars too, and again when it moves. Meetings
   that begin together are posted in reverse, because the newest notice stands in front, and at most as many as there
   are places (`Notices.room`: the four, less the errors that are up). The rest are noted as said, or they would be owed
   for ever. A meeting that begins later than all whose lines are up, or are about to be, waits for a place
   (`_turn_of`), because a fifth line would push away one that is needed sooner. While one waits, and only then, `plan`
   has the stack tell it of each notice that goes (`Notices.freed`), and plans anew when that leaves a place. One that
   was pushed off leaves none, because the newer notice has it.
   `Agenda.join` answers False when another press may do what this one did not, and the line stays then. Once the call
   opened, the meeting counts as said, so a line that was still to come does not.
6. **Counting down.** While a line is up `Agenda` holds one timer for the next full minute, and `Notices.reword` changes
   the words, and the buttons when a call came or went. The notice keeps its time and its place, so a bar in the middle
   of a turn does not show it anew. A line whose time is over by the wall clock (`agenda._over`) is ended there, because
   a notice's own time stands still while the machine sleeps. `plan` counts down first, then gives each line that is up
   the event as it is now, in the copy it came from, and takes the line away when its meeting is not there any more, not
   at that time, or not owed a line yet because the clock had been ahead. Such a meeting is forgotten and can be owed a
   line again. One whose line the person put away is remembered (`_meetings`) and is not, unless the time of its line is
   still to come: a clock that was ahead said it then, and it is forgotten too.

Brief me queues a turn through `AgentD._ask_as` with `asked_by` "meetings". Its words are Bombadil's and not typed by
the person, so nothing in them counts as the person's word for the desk or for an address, and the `ref` is a note
that only that turn is told. Its row in `turns.jsonl` has the origin `session`, as every turn that has an `asked_by`, so
[the loop](loop.md) does not count it as something the person keeps typing.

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

Disconnect ends it from every state. Four things about these states are easy to get wrong:

- **`setup` means two things.** With `steps` it waits for the person. Without, it has its link and has not been read
  yet, for example because the network is down. `watch.unfinished` tells them apart, so that `connect calendar` picks
  up the first and never puts a second link into the other.
- **Offline is not `error`.** The state stays `ok`, the copy keeps its events, and the card and the note say how old
  it is. `error` is only for what stays wrong until the person or the calendar changes it (`caldriver.FAULTS`).
- **`blocked` holds no events.** The connection is the address of the calendar's own page. `today` opens that page
  when it is the only calendar, and gives it a row that opens it when there are others.
- **`error` can come late.** The person makes a new link, connects the calendar again, and the old connection is only
  looked at after that. So a calendar that goes into `error` is compared with those that work, at the push and each time
  the lines before meetings are planned, and removed when one of them has the same `account` (`Agenda._make_way`).

The notes that go with each state are in [the contract](../CALENDAR.md#the-connection), and how long a failed look
waits is in [the look](../CALENDAR.md#the-look).

### The rows of a day

`today.events_of` picks what touches the day, from one midnight to the next in the person's zone, and folds a meeting
that is in two calendars into one row. `_line` gives each event its state, `_sub` the quieter line under it, `_free`
adds the free stretches, `_about` gives a calendar that hides its link or has stopped a row of its own, and `_fit`
cuts the day to 12 rows and counts what is still to come, with what is due going last. `_day_on` is the day an event
begins on, which for something due at exactly midnight is the day that ends then (`_by_midnight`). `_sure` is asked
before a day is called empty: every look has to have worked, and every copy has to go to the end of that day (`_covers`,
by the copy's `until`). The foot asks it too, of the last day it passes over (`_next_start`), because naming a later day
says that those before it are empty. `_whole` is asked before a stretch is called free: no calendar may hide its link
either.
`_next_call` picks the one Join that is orange. `ListFace.qml` draws a list
card with `layout` "day" with the time first in each row, and `CardHost.qml` makes that card as wide as a message
card. `page_of` is the address behind a row, or None where the calendar gives no page. The rules, one by one, are in
[the day](../CALENDAR.md#the-day).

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
| `asks` | field of agentd's `local` event for a word, at its end | The id of the notice that asks which calendar to connect, when the word came to that question. The bar shows the notice and not the words |
| `calendar` | `source` of a notice | Which calendar to connect, the copied link, what became of it, and the line before a meeting (actions `join` and `brief`) |
| `watch-meetings`, "Meeting lines" | row of the Autopilot list | The watcher of the lines before meetings, with Pause and no Stop |
| `account` | field of a calendar in the answer of `events` | [Whether two connections are one calendar](../CALENDAR.md#connecting-a-calendar) |
| `until` | field of a calendar in the answer of `events`, and of the reader's answer | [How far the copy goes](../CALENDAR.md#reading-the-file), 0 when that is not known. Whoever says that a day is empty has to look at it |
| `held` | key of one refusal of `store_secret`, and `ConnectError.held` in the client | The calendar that has the link already and is [looked at again](../CALENDAR.md#the-connection); "" in the client for every other refusal |
| `Agenda.show(day)`, `Agenda.facts(hours)` | Python, in agentd | Draw a day's card; the facts of the welcome line, without those that name an hour when `hours` is False |
| `Agenda.plan()`, `Agenda.meeting(due, late)`, `Agenda.schedule` | Python, in agentd | Work out when lines are owed; say what is owed now; the callable that takes the times, which agentd sets to `Autopilot.schedule` for `meetings` |
| `Agenda.joined()` | Python, in agentd | The connection service answers, or the wall clock moved: ask after what is waited for, draw the card again, work out the times |
| `today.day_card`, `day_line`, `day_text`, `event_text`, `facts` | Python | A day as a card, a line, words for the model and facts |
| `today.unread` | Python | What to say when no calendar could be read, "" when one was |
| `today.meeting_times`, `meeting_due`, `meeting_line` | Python | When lines are owed, the meeting one is owed for now, and its words and buttons |
| `calls.call_of`, `find_call`, `open_tabs`, `open_call`, `point_at_join` | Python | Which address is a call, and opening one |
| `BOMBADIL_CONNECT_FAKE_CALENDAR` | environment variable | With `BOMBADIL_CONNECT_ENGINE=fake`, `1` starts the store with one calendar called Work and a day made up around the present time |

## Where state lives

| What | Where | Notes |
|---|---|---|
| The private link, or the page of a hidden calendar | `connect.db` ([connect](connect.md#where-state-lives)) | In the clear, as every key there |
| The copy | `calendar.db` beside it: `/var/lib/bombadil-connect/calendar.db` (`BOMBADIL_CONNECT_STATE`) | SQLite in WAL mode, 0600, schema version 2 (`calstore.SCHEMA_VERSION`): `calendars`, with each one's name, whose it is, when it was read and how far it goes (`until`), and `events`. A file of version 1 had no `until`: it is kept and gets the column with 0, which says that it is not known. A file that is damaged or of any other version is deleted and made again. With trouble around the file, such as a full disk, it is left for the next start and the copy is in memory until then. What is deleted is written over, and Disconnect empties the write-ahead log too (`CalStore.forget`), or deletes the whole file when that fails |
| The last file's digest, the time of the last try, the trouble in the way | The driver's memory | Gone at a restart, so every start is one look |
| The day the open card is of and whether it is today's, its one timer, the notice of a calendar not read yet | `Agenda` in agentd's memory | Dies with agentd. agentd's log keeps "Showed the day." and no title |
| When the lines before meetings are owed | `~/.config/systemd/user/bombadil-watch-meetings.service` and `.timer`, and `~/.local/state/bombadil/standing/watch-meetings/` for the mark and a pause ([Autopilot](autopilot.md#where-state-lives)) | Times, and nothing of the meetings. There from the first meeting that is owed a line |
| Which meetings had their line, and the lines that are up | `Agenda` in agentd's memory | Dies with agentd, so a line that is still owed is said again after a restart |

No word of a calendar and no key is in a file of the person's, and agentd keeps no key. The service is
`bombadil-connect.service`, whose memory limit and `OOMPolicy=continue` are described in [the units and the
image](connect.md#the-units-and-the-image).

## Principles it keeps

- [Something true in 200 ms](../principles.md#something-true-in-200-ms): `today` answers from the copy and looks again
  behind the answer. The trap is to wait for the look, which is up to 30 seconds of somebody's server.
- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): joining a call puts the
  person in front of others, so Join opens the page and points, and the last press is theirs. The trap is a pointer
  that presses because the button was found.
- [Nothing runs unseen](../principles.md#nothing-runs-unseen): a calendar is looked at all day, so each one is a row
  in Connected here with what it reads, how it is and Disconnect, and the lines before meetings are a row in Autopilot
  with Pause. The trap is a second place that fetches, or a second timer for the lines, which no row would show.
- [Degrade and recover](../principles.md#degrade-and-recover): a copy that cannot be renewed is kept and its age is
  said, and one broken event costs only itself. The trap is a full day that looks free: a copy cleared when a look
  fails, or "Nothing on your calendar" said of a calendar nobody could read.
- [Quiet at rest](../principles.md#quiet-at-rest): `Agenda` has one timer while the card is open, one while a meeting
  line is up and none otherwise, but for the few tries after the service or systemd did not answer. systemd waits for
  the next line, and a look that finds nothing new writes no event. Whether the clock moved is asked in the look for new
  apps that agentd takes every 3 seconds anyway. The trap is a card that is drawn every minute to keep "now, until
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
5. Have the browser service hide the key in that link's shape, so that no answer of it gives the key out:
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
   look of the new service. Something new about a whole calendar is a column of `calendars`: then raise
   `SCHEMA_VERSION`, and give the older file the column in `CalStore._prepare`, as `until` got it, or the file is
   deleted and there is no copy until the first look.
5. Show it: a part in `today._sub` for the card, a line in `today._details` for the tool. Then add its row to
   [An event](../CALENDAR.md#an-event).

### Another place that shows the day

1. Ask through `Agenda` in agentd, or with the op `events` from another process of the person's. Do not read
   `calendar.db`: only the service's user can open it, and it says nothing of a calendar's state.
2. Write what it shows as a function of `(events, calendars, now, tz)` in `today.py`, on top of `events_of`, which
   already knows midnight, all-day dates and a meeting that is in two calendars. Read the machine's zone again first
   (`greet.read_zone`): a process keeps the one it started with.
3. Say how old the copy is where it is shown, ask `today.unread` and `_sure` before calling a day empty and `_whole`
   before calling a stretch free, and say what `today` says when nothing is connected. Take the day and the hour of an
   event from `_day_on` and `_hour_on`, or what is due at midnight lands on the wrong day.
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
| The line before a meeting: when, what, once, the countdown, and through agentd with a stand-in for systemd | `tests/test_today.py`, `tests/test_agenda.py`, `tests/test_agentd_connect.py`, with `tests/test_notices.py`, `tests/test_autopilot.py`, `tests/test_standing.py`, `tests/test_pill_qml.py` and `tests/test_notice_qml.py` (which line goes first, and the keyboard on its buttons) for what it stands on | PySide6 for the last two |
| Calls: which links, the window, the pointer | `tests/test_calls.py`, `tests/test_browser.py`, `tests/test_hypr.py` | nothing more |
| The agent's tool | `tests/test_connect_tools.py`, `tests/test_mcp_server.py` | nothing more |
| The day on a desktop, by the keyboard: the question on the line, a copied link, the card, the line before a meeting, Join and the row in Autopilot's list, with the real bar, agentd and connection service, its sample calendar and a stand-in for Chromium | `tests/desktop/driver.py`, section 31b | Docker ([the desktop test](../contributing/development.md#the-desktop-test)) |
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
  own pages. What was tried and what was not is in [the
  contract](../CALENDAR.md#what-nobody-has-checked-against-the-real-services)
  (`src/bombadil/connect/calendar_setup.py` and `src/bombadil/calls.py` say so in their docstrings).
- **A line before a meeting is said again when agentd starts anew** within those minutes, also one that was put away
  (`src/bombadil/agenda.py`, `_meetings`).
- **A setup question is not counted as a taken place.** With two red lines and "Which calendar shall I connect?" up, a
  second meeting's line pushes away the older of the two: the question, or the line of the meeting that begins sooner
  (`src/bombadil/agenda.py`, `_turn_of`).
- **A calendar app that reminds goes on doing so** beside the line. Setup turns nothing off at the calendar
  (`src/bombadil/connect/calendar_setup.py`).
- **A call the file does not carry has no Join.** Where a calendar file leaves the Teams link out, it is not looked up
  anywhere else (`src/bombadil/connect/ics.py`, `_Reader.facts`).
- **Not every row opens a page.** The address of an event's page is in the file, or is made for Google. Where there is
  neither, a click on the row does nothing (`today.page_of`, `src/bombadil/connect/ics.py`, `_Reader.page`).
- **Only a Google link says who the person is** (`caldriver.google_id`, `is_person`). In other calendars a declined
  meeting stays on the card and gets its line, and the person is listed among the guests
  (`src/bombadil/connect/ics.py`, `_Reader.facts`).
- **A dead Canvas or iCloud calendar is not replaced by itself.** Its link has nothing in it but its key, so nothing
  says that a new one is the same (`caldriver.account_of`). The person disconnects the old one in Connected here.
- **A hidden calendar is only a row with its page.** What is on it is not in the day, the clashes, the free stretches
  or the agent's answer, and only one hidden calendar of a service can be connected, because they share one page
  (`today._about`, `src/bombadil/connect/calendar_setup.py`, `_Google.day`).
- **Words of Moodle, Google and Outlook are known in English only.** In another language "Quiz 1 opens" is marked as
  due, and "is due" stands twice in a sentence (`src/bombadil/connect/ics.py`, `_OPENS` and `_MOODLE_ENDINGS`), and the
  walk cannot say what to press, though it still finds the link by its shape.
- **An event with no length that somebody made in Moodle themselves counts as due** (`src/bombadil/connect/ics.py`,
  `_Reader.due`).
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
- **A second calendar has no button.** Connected here offers one while there is none and while one is in `error`. Else
  the second is connected by typing `connect calendar` (`src/bombadil/connect/cardmake.py`, `connected_card`).
- **The walk does not say how a second look went.** When Google's page shows a calendar that is connected and does not
  work, the walk ends with "That calendar is here already. I'll look at it again." Only after a link that was copied or
  typed does the same line say what came of it (`src/bombadil/connect/calendar_setup.py`, `_take_link`).

## When it ships

The piece is Shipped when the [designed row](#what-is-built-and-what-is-designed) is built or dropped by a decision.
Then these change: the Status and Verified lines above, the table that lists what is designed, [Not built
yet](../CALENDAR.md#not-built-yet) in the contract, the row in [the roadmap](../roadmap.md), and the status block of
[the brief](../design/everyday-work-brief.md).
