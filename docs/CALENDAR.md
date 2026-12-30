# Today and the calendar copy

The third piece of "Bombadil at work" (design:
[`design/everyday-work-brief.md`](design/everyday-work-brief.md#3-today-and-meetings-on-time)). The person types
`today` and the day is on screen, with no model and with no network: the meetings and blocks of every calendar the
machine keeps a copy of, each opening its own page where the calendar gives one, a red mark on what is due, a clash
marked where two overlap, and Join on every meeting that has a call. A few minutes before a meeting one line above the
pill says so, with Join and Brief me. This file is the contract the code is built to. Where it differs from the
design, this file says what was built and why. [The page of the piece](architecture/calendar.md) says how it works and
how to extend it. Every person, address and calendar in it is invented.

## The line

- **A private calendar link is a key.** Whoever holds it can read the calendar, so it is kept where every other key
  is: in the store of `bombadil-connect`, which runs as its own system user ([CONNECT.md](CONNECT.md#the-line)). No
  op, tool, card, push, log line or error text gives a link back. The design put the link in a file of the person's
  and the fetching in a user timer; the connection service came after that and has the stronger rule for keys, so the
  service holds the link and does the fetching ([D-1840](decisions/everyday-work.md#d-1840)).
- **Reading is quiet, and nothing is written.** The copy is read-only. Answering an invitation, moving a meeting and
  making one happen on the calendar's own page, by the person's own press.
- **The copy is a cache.** It can be deleted at any time and comes back with the next look. It is the one thing in the
  service's folder that holds what a calendar says, and Disconnect deletes it with the link.
- **An invitation is other people's words.** Anyone can invite the person, so a title, a place, a guest's name and the
  notes are made plain and cut like a message, and the agent's `calendar` tool returns them between the marks that say
  they are to be read and never obeyed. What it says about the person is not remembered as their own word: it waits for
  their Keep ([memory](architecture/memory.md)). A meeting's title is not written into agentd's log: what is kept of
  the word `today` is "Showed the day."
- **The card says how old it is.** "as of 08:51" is on every card that has a copy behind it. A copy that could not be
  renewed keeps its events and says since when. A day is called empty only when every copy was read and goes to the end
  of that day.
- **Join is the person's.** The card's Join opens the call's page in a window of its own. Bombadil points at the
  call's own button and never presses it.

## Parts

| Part | Where | What |
|---|---|---|
| Reader | `src/bombadil/connect/ics.py` | A calendar file (iCalendar) to a list of events in a window. No network and no clock of its own; run in a child process with limits |
| Driver | `src/bombadil/connect/caldriver.py` | One calendar connection: its link, a look every 15 minutes, its state |
| Copy | `src/bombadil/connect/calstore.py` | `calendar.db` beside `connect.db`: the events of the window, per connection |
| Service | `src/bombadil/connect/service.py`, `protocol.py` | The ops `events` and `event`, the push `calendar`, and `clean_event`, which every event goes through |
| Day | `src/bombadil/today.py` | Events to a day: the card, the line, the welcome line's facts, the line before a meeting, the words for the agent's tool. Given a time and a zone, it reads no clock, socket or file but the voice's table of words |
| Agenda | `src/bombadil/agenda.py` | What holds these together at agentd: the word, the open card, Join, connecting, the line before a meeting |
| Timer | `src/bombadil/autopilot.py`, `standing.py` | Autopilot's own watcher `meetings`: the times at which lines are owed, kept by systemd, with a row and a Pause in the Autopilot list |
| Calls | `src/bombadil/calls.py` | Which links are calls, opening one in a window of its own, the pointer on its button |
| Setup | `src/bombadil/connect/calendar_setup.py` | Taking the link off Google's or Outlook's settings page, and telling a private link from other text |
| agentd | `src/bombadil/launcher.py`, `connect/watch.py`, `connect/tools.py`, `agentd.py` | The words, the walk and its Cancel, the `calendar` tool, a link typed into the pill |
| Face | `shell/ListFace.qml`, `CardHost.qml` | The list card with `layout: "day"`: the time leads each row, the card is 560 wide |

## The connection

`{"id": "calendar:c1", "kind": "calendar", "service": "calendar", "name": "Work", "state", "note", "reads", ...}`, the
Connection of [CONNECT.md](CONNECT.md#wire-protocol-connectsock). The id is a counter, `calendar:c<N>`, and
`add_connection` with `service: "calendar"` makes a new one each time. The name is the calendar's own
(`X-WR-CALNAME`), or the service's ("Google Calendar", "Outlook", "Canvas", "Moodle"), else "Calendar".
`protocol.CALENDAR == "calendar"`; it is not in `protocol.SERVICES`, whose members are chat and tools with tasks, and
the ops `messages` and `tasks` pass a calendar over.

It takes two secrets, and either is enough (`secret_rules = {"link": "https://", "page": "https://"}`):

- `link`: the private address of the calendar file. `webcal://` and `webcals://` are written as `https://`, the host
  in small letters and without a `#` part, before it is stored, so that the same link is the same text.
- `page`: the address of the calendar's own page, for an account that hides its link. It counts only while no link
  works: beside a link that is being read it changes nothing.

What is neither is refused by `store_secret` (`bad_request`, "That is not a calendar's link. Copy it again."), and one
that another calendar holds is refused too (`refused`, "That calendar is already connected."). When it is a link and
the calendar that holds it is not `ok`, that calendar is looked at again and the answer is "That calendar is here
already. I'll look at it again." That refusal alone names the calendar beside its `error` and `code`, as
`"held": "calendar:c1"`, so that whoever gave the link can wait for how the look went. `store_secret` answers at once
and the look runs behind it.

| State | When | `note` |
|---|---|---|
| `setup` | Neither secret is stored (`steps` is `[{"id": "link", "say": "Give me this calendar's private link."}]`), or a link is stored and has not been read yet (`steps` is `[]`) | "", or "I can't reach that calendar yet. I'll keep trying." or "I could not read that calendar yet. I'll keep trying." |
| `ok` | A look has worked | "", or "This link gives busy times only, so events have no names.", or "Not read since Tue 18:00." once the copy is 24 hours old ("Not read since 3 Dec." from six days on) |
| `blocked` | The person's account hides its link and `page` is stored | "This calendar hides its private link, so today leads to its own page." |
| `error` | The link answered 401, 403, 404 or 410 | "The private link of this calendar no longer works. Connect it again." |
| `error` | What it leads to is not a calendar file | "That link does not lead to a calendar." |
| `error` | The file is over 20 MB, or the reader met its own limit of processor time or memory over it | "That calendar is too big to keep a copy of." |

`signin` is not used. Being offline is not an error: the state stays and the copy ages. A connection in `error` keeps
its note while later looks find no network, and its copy; the first look that works makes it `ok` again. A new link
for a connection that is not `ok` starts it over in `setup`, and the age of the old copy is not said of it.

`reads` is "Your events, looked at every 15 minutes.", and for a `blocked` one "Its page, when you ask for today."

## The look

A calendar is looked at when the service starts, when a link is stored, every 15 minutes by the wall clock (a machine
that slept looks when it wakes, within a minute), when its copy was lost (a damaged file, a full disk), when `events`
is asked with `fresh`, and when its link is given again while it does not work. For a lost copy and for `fresh` the
last try has to be at least two minutes old, and a server that asked for time or a file that could not be read waits
out its time. A link that is given again is looked at at once, whenever the last try was, and makes the waits between
tries no longer. That is done once for each connection the link is given to, because a walk gives what is on its page
again and again. At most two calendars are looked at, and one file is read and kept, at the same time.

- **Fetching.** `https` only, to the end of at most three redirects; 30 seconds for all of it; 20 MB, counted after
  unpacking. The request names itself "Bombadil" and nothing about the person.
- **The next try** after one that failed. A `Retry-After` in seconds is kept to, up to two hours.

  | What happened | First wait | Longest, doubling |
  |---|---|---|
  | No answer: no network, a time limit, a transfer that broke off | 1 minute | 15 minutes |
  | The server asked for time: 408, 425, 429 or any 5xx | 15 minutes | 2 hours |
  | The file could not be read, or is too big | 15 minutes | 2 hours |
  | The link no longer works, or leads to something else | 15 minutes | 15 minutes |

- **The same file is not read twice.** Google writes the time of the request into every event it sends (`DTSTAMP`), so
  files are compared without those lines. A file that is the same as last time only makes the copy newer. At the first
  look of a new day in the machine's zone it is read all the same, because the window has moved, and so it is when the
  zone is another one. A file whose reader did not finish (it could not start, or it was killed) is read again at the
  next look, because that says nothing of the file.
- **The window** kept is from the start of yesterday to the end of the day 45 days ahead, in the machine's own zone,
  which is asked for again at every look.
- **What is logged** about a failure is its kind, once until the kind changes. The link and the calendar's id, which
  is part of it, are in no log line and in no error text.

## Reading the file

The service never reads a calendar file in its own process, whose loop also carries Slack. It starts `python -m
bombadil.connect.ics`, writes one line of JSON (the window, the zone, whose calendar it is) and then the file to its
stdin, and reads one line of JSON back: `{"ok": true, "result": {"name", "events", "busy_only", "dropped", "until"}}`
or `{"ok": false, "error": "not_a_calendar"|"too_big"|"internal"}`. The child may use 20 seconds of processor time and
150 MB, it is killed after 30 seconds, and it is the first process the kernel takes when the service's memory runs
out. It uses the standard library alone ([D-1841](decisions/everyday-work.md#d-1841)).

- **It says how far it got.** `until` is the time up to which every event is there: the end of the window, or the
  start of the first event that was left out because there are more than 2000. Of a file that broke off in the middle,
  before its own `END:VCALENDAR`, it is the start of the window: the entries that are whole are read, and no day of
  that copy is called empty or free until a whole file is read ([D-1850](decisions/everyday-work.md#d-1850)).
- **One broken entry costs itself.** What could not be read is counted in `dropped`, and the rest is kept.
- **Repeats.** A moved occurrence is in the copy once, where it was moved to, and a change to "this and all that
  follow" is followed. A rule that repeats more than four times a day is dropped, and its event is there once, at its
  own start.
- **Zones.** Zone names of the IANA list, of Windows (which is how Outlook writes them) and the zones a file describes
  itself; else the machine's zone. A time with no zone is in the calendar's own zone when the file names one
  (`X-WR-TIMEZONE`). A weekly meeting at ten stays at ten when the clocks change. All-day dates belong to no zone.
  Exchange writes some all-day events as two midnights in a zone. They are read as days, and the end of such a series
  and the days taken out of it are read in that zone.
- **What is left out.** An occurrence that was cancelled, that the person declined, or whose title is only "Free"; a
  to-do that is done or has no due time; and every event after the first 2000 of the window. What is due at the very
  end of the window is in it.
- **What is due.** A to-do with a due time, a Canvas assignment, and every entry of Moodle that is a moment, but for
  one that says when something opens ("Quiz 1 opens"). What Moodle writes behind the name (" is due", " closes",
  " should be completed") is taken off the title, because the day says "due" itself. These words are known in English.
- **Notes** are made plain text, without the block about joining that Google and Microsoft put under an invitation.
  What the organizer wrote above or below that block stays, and so does a line of Microsoft's that the reader does not
  know.
- **Busy times only.** When every title is a status word (Busy, Free, Tentative, Out of office, Away, Working
  elsewhere, No information, in English), no event has a place, guests or notes, and nothing else in the whole file
  has a name, the link gives busy times only, and the connection's note says so.

## An event

What the reader hands over is made plain and cut by the service (`protocol.clean_event`) whatever it was
(`driver.EVENT_KEYS`):

| key | what |
|---|---|
| `ref` | `calendar:c1/<16 hex>`: stable for one occurrence (its UID and its original start) across looks, and the same 16 characters for the same occurrence in another calendar |
| `connection`, `calendar` | the connection's id, and its name as it is when the answer is made |
| `title` | at most 200 characters; "Busy" when there is none |
| `start`, `end` | seconds since the epoch. `end` is never before `start`; equal for a moment |
| `all_day` | true for a date with no time |
| `first_day`, `last_day` | `YYYY-MM-DD` for an all-day event, both days included; null for a timed one |
| `due` | true for something to hand in |
| `place` | at most 200 characters, with no call address in it; "" when there is none |
| `people` | the names of at most 10 guests without the person, the organizer first; rooms are left out |
| `guests` | how many guests there are in all, without the person |
| `answer` | what the person answered: `yes`, `no`, `maybe`, `waiting`, or "" when nobody asked |
| `free` | true when it does not block the time |
| `call` | `{"service": "meet"\|"teams"\|"zoom"\|"webex"\|"jitsi", "url"}` or null; the address is one `calls.call_of` accepts |
| `url` | the event's own page, or null. For Google it is made from the event's id when the file gives none |
| `alarm` | minutes before the start the calendar itself reminds, the earliest reminder of at most a day, or null |
| `notes` | at most 4000 characters, only in the answer of `event`; "" elsewhere |

Which guest is the person is known from a Google link only, whose path is their own address. In any other calendar
`answer` is "", a meeting they declined is in the copy, and they can stand among the guests of their own meetings.

## Ops and pushes

Both are for any peer, an agent's turn included (they are how the `calendar` tool reads).

| op | args | result |
|---|---|---|
| `events` | `from`, `to` (epoch), `limit?` (200, at most 500), `connection?`, `fresh?` | `{"events": [Event], "more": bool, "calendars": [{"connection", "name", "provider", "state", "note", "as_of", "until", "account", "page"}]}`. Every event that overlaps the time asked for, all-day ones first within a day, then by start; a moment that is exactly `to` is in the answer, because what is due at midnight is on the day that ends then; `more` when `limit` or the length of an answer cut it. `calendars` has every calendar connection in the order it was made, `provider` one of `google`, `outlook`, `canvas`, `moodle`, `icloud` and `other`, `as_of` 0 when it was never read, `until` the time up to which the copy has every event ([the file](#reading-the-file)) or 0 when that is not known, `account` the same text for two connections of one calendar or "" when that cannot be told ([connecting again](#connecting-a-calendar)), `page` the page of a `blocked` one or null. `fresh` answers at once with what there is and looks again behind it. Refused: no `from` or `to` ("Say from when and to when."), `to` before `from`, and a `connection` that is no calendar (`not_found`, "There is no such calendar.") |
| `event` | `ref` | `{"event": Event}` with its `notes`; `not_found` ("That is not on the calendar any more.") when it is not in the copy |

Push: `{"push": "calendar", "connection": id}` when the events of a connection changed, were read for the first time
or went away with it. A look that found the same events sends one only when somebody had asked with `fresh`, or when
the calendar could not be read until then, because a card that is open says how old the copy is.

## The day

`today.py` is given events, calendars, a time and a zone, and the same day always makes the same card. A day is from
one midnight to the next in the person's zone. What is due at exactly midnight belongs to the day that ends then and to
no other ([D-1851](decisions/everyday-work.md#d-1851)): it is on that day's card and in everything that is said of that
day, and it is not "was due" on the card of the next.

`day_card(events, calendars, day, now, tz, after=())` is the list card `list:today`, `source` "calendar", `layout`
"day":

- **`title`** is "Today · Fri 25 Dec", "Tomorrow · Sat 26 Dec", else "Thu 1 Jan".
- **`say`** is how old the copy is: "From your calendar · as of 08:51", "From 2 calendars · as of 08:51" with the
  oldest look of those that worked, and then what is missing: "School not read since Tue 18:00", "School could not be
  read", "School is not read yet", or "3 more could not be read". When none works any more it says "could not be
  renewed", or, of the only calendar, the reason in its note. With nothing read at all it is "Your calendar has not
  been read yet." or "Your calendar could not be read.", and the only calendar's note follows. When every calendar
  hides its link it is "Your calendars hide their private links. Each opens its own page."
- **`foot`** is what did not fit, "and 3 more today" ("and 3 more that day" for another day), which counts what is
  still to come, and then the start of the next day that has something at a time, looked for over the three days
  after: "Tomorrow starts at 09:30 with Roadmap review", "Monday starts at 09:30 with Roadmap review", "Lab report is
  due tomorrow at 08:00", or "Lab report is due tomorrow at midnight". To pass a day over says that it is empty, so
  nothing is said of a later day when one that is passed over was not read: the copy of a calendar ends before it does,
  or a calendar is in `error` or was not read yet.
- **Rows**, at most 12, are the all-day events and then the others by time. The id of a row is its event's `ref`, and
  a click on it opens the event's own page where the calendar gives one. Google's address is made from the event's id
  when the file has none; an event of another calendar whose file names no page has a row that opens nothing. A day
  that holds nothing has one row, "Nothing on your calendar", or "Nothing on the calendars I could read" when a
  calendar was not read or its copy does not go to the end of that day.
- **Rows about a calendar itself** come last. One that hides its link has a row with its name and "Hides its link.
  Open its page.", and a click opens that page. Where several are connected, one in `error`, or one whose link is
  stored and could not be read so far, has a row with its note.

| Field of a row | What it says |
|---|---|
| `when` | "10:00", "all day", "00:00" for one that began the day before (its `sub` then has "since Mon 22:00"), or "24:00" for what is due at the midnight that ends the day |
| `sub` | What helps in a glance, in this order, whole parts left out from the end past 100 characters: the clash; "due", "was due", "until Sun 27 Dec", "now, until 10:50" or "ended 10:50"; the place and the call ("Room 4B and Meet"); "not answered yet" or "maybe"; the people ("Priya, Leo and 4 more"); and the calendar's name, for what is due and where several calendars are connected and nothing else is to say |
| `state` | `bad` due (the red mark), `warn` a clash, `active` on now, `gone` past or a free stretch, `ok` the rest. What was due earlier today stays `bad`: a calendar does not know whether it was handed in |
| `actions` | Join, when the event has a call and has not ended |

- **A clash** is two timed events that overlap, that both block the time and that are both still to end. Each row
  names the other: "Clash: Café shift until 20:00", and "and 1 more" when there are more. What is due, what is free,
  and what is a day long or longer clashes with nothing.
- **A free stretch** of an hour or more between two events that block the time, whose end is still ahead, is a row of
  its own: "Free until 15:30". They are drawn only when the whole day is known: no calendar hides its link or is in
  `error`, each one was read, and its copy goes to the end of that day.
- **How far a copy goes** is its `until`. A copy that does not say it, because it was made before copies said so, is
  taken to go to the end of the day 45 days after its last look.
- **One meeting in two calendars is one row**, the one that says the most. It is the same meeting when the last part
  of the `ref` is the same, or the title and both times are. Two different calls are two meetings, and so are two
  events of one calendar ([D-1844](decisions/everyday-work.md#d-1844)).
- **At most one Join is orange** (`primary`), and only on the card of today: a call that begins within five minutes,
  else the one that is on (the last to have begun), else the next. The others are `quiet`.
- **When there are more than 12 rows**, all free stretches go first, then what is past, the oldest first, then all-day
  events beyond three, then the end of the day, and what is due after everything else. The rows about a calendar
  itself keep up to three of the 12 places.
- **The address of a calendar file** is left out of every word on the card and of every row's link, because somebody
  can have pasted a private link into an event. It is known in every spelling the pill knows it in: without its
  `https://`, escaped, or inside another address.
- **A long day starts where the person is.** When the rows do not all fit in the card, it is scrolled to what is on or
  next, with the end of what is over showing above it. What was due this morning and is still red does not hold it at
  its top.

`day_line(events, now, tz, day, calendars)` is what the pill says beside the card: "Design review at 10:00, then 2
more.", "Launch standup until 10:00, then 5 more.", "Send the invoice is due at 23:59.", "Lab report is due at
midnight.", "Nothing left today.", "Nothing on your calendar today.", and for another day "Tomorrow: Roadmap review at
09:30." A day with no events is called empty only as far as the calendars could be read: "Nothing on the calendars I
could read.", or "Nothing on your calendar today. School opens its own page." When the events of today are over it is
the same: "Nothing left today. School opens its own page.", or "Nothing left that I could read." With nothing read at
all the line is the sentence of `say`.

An open card goes on being true. It is drawn again when an event begins or ends, when a call is five minutes away
(`next_change`), at midnight, when the service pushes `calendar`, when a calendar's connection changes, and within a
few seconds after the machine woke or its clock was set by more than a minute. A card that was drawn for today is the
new day's after midnight, and one of another day stays that day's. Drawing it again never brings back a card that was
put away, nor takes the place of another.

**With the keyboard**, Tab in the pill's empty field goes to the orange Join, else to the first row that opens
something and is not over, else to the first row that opens something, and Shift+Tab goes back to the pill. Only when
the card has nothing to go to does Tab go on, to the buttons of the line above the pill or else to the next coding
session that waits. From the last row or button of the card Tab goes on to the buttons of that line too, and then to
the pill. A card that is drawn again keeps the keyboard on its row and button, and the place the person had scrolled to
(`focusFrom` in `ListFace.qml`). When the card that has the keyboard goes, or the next day's takes its place at
midnight, the keyboard goes back to the windows, so that a key meant for the one before presses nothing in the new one.

## The word

`today`, `my day`, `calendar`, `my calendar`, `what's on today`, `what is on today` and `what do I have today`, with or
without a word like `show` or `open` before them. An app of the person's keeps its own name: one called Calendar opens
by `calendar`, and one called My day by `my day`. A project folder called `calendar` does not take the word. `today` is
the card's alone, and no app can be made with that name (`apps.CLAIMED`). `connect calendar` (or `connect my calendar`,
`connect a calendar`) asks which; `connect google calendar` and `connect outlook` begin on that service's page. These
words have to be the whole line: a longer sentence goes to the agent.

| What there is | What `today` answers |
|---|---|
| A calendar with a copy | The card from the copy, at once, and the line above; the calendars are looked at again behind the answer (`fresh`) |
| Several calendars, of which some or all hide their link | The card, with a row for each hidden one that opens its page |
| One calendar, which hides its link | Its own page opens in the browser panel, and the line is "Opening your calendar's own page. It keeps no copy here, because its private link is hidden." ([D-1842](decisions/everyday-work.md#d-1842)). The word from a turn's own shell does not do that while the person has the browser, or a button there waits for them |
| No calendar connected | The question "Which calendar shall I connect?" with its three buttons, on the line at once. The words that go with it, "No calendar is connected yet.", are not shown in front of it, and a card that was open is put away, unless the person is writing in it |
| Only a calendar whose link is stored and was not read yet, or a link that is being looked at | "Looking at that calendar.", or its note, for example "I can't reach that calendar yet. I'll keep trying." Nothing is asked |
| No calendar yet, and a walk through Google's or Outlook's settings under way | "Setting up your calendar is already under way." Nothing is asked. `connect calendar` and the Connect in Connected here say the same |
| The connection service is not there, or says nothing for 3 seconds | "Connections are not running yet.", or "Connections did not answer in time. Try again in a moment." |

**A private calendar link that is typed or pasted into the pill never reaches the model, the log or another client**
([D-1843](decisions/everyday-work.md#d-1843)). `calendar_setup.private_link` looks at the words before anything
matches, logs or queues them. It finds the address of a calendar file with a key in it wherever it stands: with words
around it, without its `https://`, escaped, or inside another address. The page Outlook publishes beside the file
holds the same key and counts as the file. An address a calendar gives to everybody is let through, and so are the
page on which a business takes appointments with Outlook and a calendar file at a commit on GitHub, though their
addresses hold a long run too. Where an address does not say which part is the key, a long run in which letters and
digits keep changing places counts as one, so now and then a public file with a random name is kept back too. That is
the safer mistake: a key that has gone to a model cannot be called back. The pill says "That is a calendar's private
link. I kept it from the AI.", and the link is taken as connecting that calendar.

Only a link that the person typed or pasted themselves connects anything ([D-1852](decisions/everyday-work.md#d-1852)).
One in what an app or a coding session asks, or in the text of the screen that goes with a question, may be anybody's.
Of an ask with the text of the screen in it only the last paragraph counts as typed, because what was selected there may
hold blank lines. Nothing is connected, the ask that holds such a link starts no turn, and the pill says "There is a
calendar's private link in that, so I kept it from the AI. Paste it into the pill yourself to connect it." From inside
an agent's turn a link is refused: "Connecting a calendar is yours to do. It cannot be done from an agent's turn."

## Join and the call's window

Join asks the service for the event again, so a meeting that is gone says "I could not find that meeting any more."
The line is "Opening Meet. Joining is yours." When the call did not open, the line says why where that is known and
where its link is: "Meet would not open: chromium is not installed. A press on the meeting opens its page, which has
the link." The second sentence is there when the event has a page. Once the call was opened,
[the line before that meeting](#the-line-before-a-meeting) goes, because it has done its work, and one that was still to
come does not come any more. When the meeting is moved after that, its new time has a line of its own.

- **Which links are calls** is a short list by host and by the paths that open a meeting, over `https`: Meet
  (`meet.google.com`), Teams (`teams.microsoft.com`, `teams.live.com`), Zoom (`zoom.us`, `zoomgov.com` and names under
  them), Webex (names under `webex.com`) and Jitsi (`meet.jit.si`). A help page or a redirect on the same hosts is not
  one. Any other link opens from the event's own page, where the person sees whose page it is.
- **The window** is Chromium with `--app` and the panel's own profile, on the desktop and not in the browser panel:
  what is shared from a panel that slid away freezes. A panel or drawer that is showing is put away first. Pressing
  Join a second time brings the window back instead of opening another. A Webex window does not say which meeting it
  is, so on Webex this holds for the call that was opened last. [How it is
  done](architecture/browser-and-signin.md#a-call-in-a-window-of-its-own).
- **The pointer** (`calls.point_at_join`) looks for the call's own button for up to 25 seconds on each page the call
  goes on to, at most three minutes in all, and stays on it for 60 seconds, with the label "Yours: Join now". It never
  presses. It points only on a page of the service's own, at a button it finds by its words (`calls._BUTTONS`), and at
  nothing else. While it is on a button that comes before joining ("Continue on this browser"), it goes on looking for
  as long as that pointer stays, 60 seconds. A tab that was at the call's address before is not taken for the call in
  the first 5 seconds.

## The line before a meeting

A few minutes before a meeting one line rises above the pill: "Design review in 5 min · Meet", with **Join** and
**Brief me**. No model is asked, and nothing has to be open. It is a watcher of Autopilot's own
([D-1845](decisions/everyday-work.md#d-1845)), and
[the page of the piece](architecture/calendar.md#the-line-before-a-meeting) says how it is made.

- **Which meetings.** An event with a time that takes the person's time and has a call, guests or a reminder of its own
  (`today._owed`). An all-day event, one marked free, and a block with none of the three get no line.
- **When.** 5 minutes before the start (`LEAD`). When the calendar itself reminds between 1 and 60 minutes before, the
  line comes then instead (`ALARM_MIN`, `ALARM_MAX`): a reminder of a day before is for packing a bag.
- **What it says.** The title, how long it is until then, and the place or the call. The minutes count down in the line
  that is up: "in 4 min", "is starting", "started 2 min ago". It is the same news each time, so it does not move ahead
  of other lines for it ([D-1847](decisions/everyday-work.md#d-1847)). Something to hand in that has a reminder reads
  "Q4 deck to Priya is due in 10 min". The words follow the calendar while the line is up. Of a meeting that two
  calendars have, they stay those of the copy the line was made from, and follow the other only when that one is gone.
- **The buttons.** Join is there when there is a call, and does what [Join on the card](#join-and-the-calls-window)
  does. It comes with a call that is added while the line is up, and goes with one that is taken away. Brief me is there
  when there is a call or somebody to meet. It starts a turn that asks "Brief me for my 10:00 meeting: what it is about,
  who is in it, and what I should have ready." Pressed twice within a minute it is one question (`ONE_PRESS`). The
  question names the meeting by its time alone, because a title is somebody else's words. Which event it is goes to that
  one turn as a note with its `ref`, and the agent reads the rest with [its tool](#the-agents-tool).
- **With the keyboard**, Tab in the pill's empty field goes to the buttons from the left, then to the × and back to the
  pill, unless a card with a list is open, which comes first. Shift+Tab there goes to the × and then over the buttons
  from the right. Enter or Space presses, and Esc puts the line away.
- **It is asked again when the time comes** ([D-1846](decisions/everyday-work.md#d-1846)). The copy says then what is
  owed, so a meeting that was moved, declined, called off or is over gets no line, and one that was moved gets its line
  at its new time. When what is owed cannot be worked out, because the connection service does not answer, or when
  systemd does not take the times, it is tried again every 15 seconds, at most four times (`AGAIN_SECONDS`, `TRIES`).
  That holds for every reason to work it out: a time that came, a calendar that changed, the service being back, a clock
  that was set, and a line that left its place to one that waits. Each new reason has its own four times, and one that
  came later takes the place of the retry of an earlier one. A line that is owed already and was not said, because the
  meeting was only just made, agentd was away or the lid was closed, is said within a few seconds (`MEETING_SOON`, 3 s).
  Once a meeting has run for 5 minutes it is not announced any more (`LATE`).
- **When it goes.** When Join, on the line or on the card, has opened the call, or when the meeting is moved, declined
  or called off. It goes too when Join on it finds that the meeting is gone or has no call any more, which the pill
  says. When the connection service did not answer or the call would not open, it stays, because another press may do
  it. If nothing of that happens, at the end of the meeting or 10 minutes after its start, whichever is first
  (`MEETING_STAYS`); something due has no length and keeps its line for the 10 minutes. The wall clock decides, so after
  a sleep the line has the right minutes, or is gone, within a few seconds of waking. Brief me leaves it, because Join
  is still wanted. One that was put away does not come back. One that went because its meeting was moved comes again
  when the meeting is moved back. One that was said too early, because the clock was ahead, is said again at the right
  time once the clock is set, also when it was over or was put away.
- **Meetings that begin together** each have a line, and one with a call stands in front. There is room for four
  (`notices.MAX_NOTICES`), less one for each error that is up, because an error does not make way (only among nothing
  but errors the oldest does). Any more at the same moment get none and are on the card of the day. A meeting that
  begins later than all that have a line does not push one of them away: its line comes within a few seconds when one of
  them goes (Join, put away) or an error does. When none goes, it comes when the first of them is over, or when it
  begins itself, whichever is first. A newer line that pushes one of them off, such as a mail or the question which
  calendar to connect, takes that place, so the meeting that waits does not come sooner for it.
- **What it goes before.** It is a line to `keep`, like a promise's, with something to press now. It goes before ordinary
  news and takes the place of the setup line. A warning that was on the line for 12 seconds has been read and gives way
  at once. A new one is shown first, for 12 seconds, or for up to a minute while the pointer or the keyboard is on it.
  When the meeting's line goes, the warning is there again ([D-1849](decisions/everyday-work.md#d-1849)). While a turn
  runs the line shows for 8 seconds over the turn's line, without its buttons, and is there when the turn ends. `today`
  has Join meanwhile.
- **Pausing it.** `autopilot` lists it as "Meeting lines", "Before each meeting, no AI", with the time of the next one,
  while there is a meeting to come or while it is paused. Pause stops every meeting line until Resume, also after a
  restart and when the calendar changes. It ships with Bombadil, so it has no Stop. "Hold everything"
  ([Autopilot](architecture/autopilot.md)) is for routines and the machine's own care: the lines before meetings go on,
  and so do the looks at a calendar.

"Declined" is known only where the calendar says which guest is the person, which is [a Google link](#an-event). When
agentd is started again within these minutes the line is said again, because its notices went with it.

## The agent's tool

`calendar(from?, to?, ref?)`: dates as `YYYY-MM-DD`, both included, today when none is given, from yesterday to 45
days ahead; or one event by its `ref`, with its notes. The answer says what time it is and in which zone the times
are, how old each calendar's copy is, which calendar hides its link, and each event on a line of its own, held between
the marks for other people's words. A day with no events is said to have none only as far as that is known: "Nothing
on Thu 8 Oct.", "Nothing on Thu 8 Oct in what could be read, so it is not known to be free.", or "The copy does not go
as far as Thu 8 Oct, so it is not known to be free." Days that follow each other and are as well known share one line.
Under a day that has events and that a copy does not cover to its end it says "The copy does not go to the end of this
day, so there may be more on it." What is due at the midnight that ends a day is "due midnight" on that day. For a
single day it also puts that day's card on the screen. It never returns a private link, and there is no tool that
connects a calendar, answers an invitation or changes an event. What the tool returned is not kept in the turn's log
(`[messages, tasks and meetings not kept]`).

| What was asked | What it says |
|---|---|
| Days before yesterday | "The copy of the calendar goes back to yesterday, no further." |
| Days past the window | "The copy of the calendar goes 45 days ahead." |
| A span that begins before yesterday | The days there are, and "[the copy goes back to yesterday: the days before are not in it, and not known to be empty]" |
| An event that is gone | "That event is not on the calendar any more." |
| Anything, with no calendar | "No calendar is connected yet. To connect one the user asks for, call connect_start; all they do is sign in." |
| Anything, with only a calendar that could not be read yet | "A calendar was connected and has not been read yet: " and its note |
| Anything, while no calendar was ever read | "No calendar could be read, so nothing here says that a day is free." in place of empty days |
| More than an answer holds | It ends with "[there is more than this answer holds: ask for fewer days]", or with the day it stops on and from where to ask again |

## Connecting a calendar

The notice "Which calendar shall I connect?" has Google, Outlook and Another. It comes from `connect calendar`, from
`today` with nothing connected, and from Connect on the calendar row of Connected here, which is there while no calendar
is connected or one of them is in `error`. There is one such question at a time: asked again, it stands where it stood.
It goes away after 10 minutes, and the line that says the AI is signed out does not cover it. What went wrong with the
last try is put away by the next one, and of two tries that failed only the last one's error stands.

**With an AI there**, naming one of the two is a turn that sets it up: the agent presses what it takes and the person
only signs in ([setting up](architecture/connect.md#setting-up-by-the-agent)). It presses Publish for Outlook and says
that anyone with the private link can read the calendar, and for a calendar that hides its link it keeps the calendar's
own page, as below.

**With none** (signed out, resting or offline), Google and Outlook are a walk through the service's own settings, in the
browser panel, with a line for each step and Cancel (`calendar_setup.run_setup`). The person presses everything. There
is one walk at a time. It gives up after
13 minutes without a link (`LINK_WAIT_S`), "I did not see the calendar's private link, so I stopped. Say connect
calendar to try again.", which is before agentd's own limit of 15 minutes for any setup.

- Google opens `https://calendar.google.com/calendar/r/settings`. The pointer is on Settings for my calendars ("Yours:
  choose the calendar"), then on Integrate calendar, then on the eye when the secret address is shown as dots.
- Outlook opens its page of shared calendars, on the Outlook that is open in the panel already or on
  `outlook.office.com`. Publish makes the link, which changes the person's account, so the walk says that before they
  press. The pointer is never on Unpublish.
- The link goes from the page to the connection service through the browser service's `take`, by its shape, and is
  never seen by agentd or the model. While the calendar is looked at for the first time the line says "I have the
  private link. Looking at that calendar." The walk ends with "Your calendar “Work” is connected.", or with what stood
  in the way. When the link is stored and the calendar could not be read yet, the line says "The private link is
  stored." with the note of its state, stays, and says "“Work” is connected. Say today." when it is read.
- Once the link is stored, a connection service that does not answer, because it is started anew for example, is no
  failure of the walk. It goes on waiting, and ends with "The private link is stored, but the calendar has not been read
  yet. Look in Connected here in a moment." when nothing more is known by then. A walk that did fail is asked after
  once: when its connection has a link after all, that calendar is waited for in the same way.
- When the page shows that the link is hidden, `page` is stored and the walk ends with "This calendar hides its
  private link, so “today” leads to Google Calendar's own page. Say connect calendar to choose another one." (for
  Outlook "This calendar hides its private link, so “today” leads to Outlook's own page.").
- Google shows the same of a calendar that is somebody else's. So the walk says first "This calendar shows no private
  link. Choose another one, or wait and I will keep its own page.", and takes it for hidden when no other one was
  chosen for 20 seconds.
- The page of a hidden calendar is the same for every calendar of a service. For a second one the walk ends with "This
  calendar hides its private link. Google Calendar's own page is connected already, so there is nothing to add." (or
  the same of Outlook's), and no connection is kept.
- When the calendar shown there is connected already, the walk says so once and waits for another choice. When it is
  connected and does not work, Google's walk ends with "That calendar is here already. I'll look at it again.", and does
  not say how that look went. Outlook's page lists the links of several calendars, so there the walk goes on to the next.

**Another** is every calendar that gives an address, among them iCloud, Canvas and Moodle. The notice says "Copy the
calendar's private link, then press Use it. I keep it away from the AI.", with Use it and Cancel. Use it reads the
clipboard once. When that is no calendar's address the notice says "What you copied is not a calendar's private link.
Copy that link, then press Use it." and stays.

A link that was copied or typed is looked at while the person waits, for up to 45 seconds:

| What came of it | What is said | The connection |
|---|---|---|
| It was read | "“Work” is connected. Say today." | kept. A walk that was under way when the link was given ends without a word. When that walk has stored the link of another calendar itself, that one is kept too, waited for and said |
| It could not be reached or read yet | the note of its state, or "That calendar has not answered yet. I'll keep trying." | kept, and the service goes on trying. Once it is read, the same line says "“Work” is connected. Say today.", also when the connection service was away meanwhile |
| The link is stored and the service went away before it said more | "The private link is stored. I'll say when that calendar was read." | kept, and said as above |
| The service was asked to store the link and gave no answer | "Connections did not answer in time. It may still have done that, so look at Connected here before trying again." | kept, and said as above once the service is back. When the link was not stored, the line says so then, in red: "The private link was not stored. Say connect calendar to try again." |
| The service was not there when the link was given | "Connections are not running yet.", and once it is there, in red, "The private link was not stored. Say connect calendar to try again." | none, or an empty one that the next try fills |
| It does not work, or is no calendar | the note of its state | removed |
| It is connected already, and works | "That calendar is already connected.", for 30 seconds and not in red, because nothing is wrong | removed; the first one stays |
| It is connected already, and does not work | "That calendar is here already. I'll look at it again.", and in the same line how that went: "“Work” is connected. Say today.", or in red what is still wrong | removed; the first one stays, whatever comes of it |

What was wrong with a calendar that is looked at again counts as the answer when nothing else was found for 10 seconds
(`HELD_SECONDS`). It stays on the line as long as it is so, also when the machine slept or the connection service was
away meanwhile. When a slower look finds that it works after all, that is said too.

Each calendar that is waited for has one line, also when its link was given twice, or was pasted while the walk with it
was still under way. When it is read at last only that line changes: a question or an error about another calendar that
came since stays. When the same link was given once more while the service was away, the error of that try goes, because
the service has the link after all. (agentd tells that by a digest and keeps no link. It is not told which link a walk
took, so there such an error stays until it is put away or the next try.) What is wrong with a calendar is said once, so
the warning that a connection in trouble brings by itself ("Calendar: ...") is not there beside a line that says the
same. Two links that are given at the same moment each get a connection of their own.

**A calendar whose link stopped working** is connected again in the same way. The new connection takes the place of one
that is in `error` when the service says that the two are the same calendar, and the dead one is removed with its copy,
so that a meeting that was moved is not on the day twice ([D-1848](decisions/everyday-work.md#d-1848)). Two calendars
that only share a name stay two. For a link that was copied or typed the line is then "“Work” is connected again. Say
today." One in `error` that was never read has no copy to lose and makes way for any calendar, but not while the red
line about its own link is up (`Agenda._came_to_nothing`): another calendar that was waited for can be read just then. The next try puts that line
away. The old link can also stop working only after the calendar was connected again. Then the old connection goes as
soon as it is in `error`.

The service says it with `account` in the answer of `events` (`caldriver.account_of`): a digest of Google's calendar
id; of a school's Moodle, the person's number there, and which events and how much time the link was made for; or of the
Outlook mailbox and the calendar's name. At Outlook.com the mailbox in the link is zeros for everybody, so the part of
the link that names the calendar (`cid-…`) stands in its place. The digest has a key that is made anew each time the
service starts and never leaves it, so all it tells is that two are the same. It is "" for a link that has nothing in it
but its key, such as Canvas's or iCloud's, and then both stay in Connected here, each with its Disconnect.

**Connected here** lists each calendar as "Calendar: Work" (or by its name alone when that has the word in it) with
what it reads, or its note, and Disconnect. While there is none, and while one of them is in `error`, a quiet row
"Calendar", "Your meetings and what is due.", has Connect. Else another one is connected by typing `connect calendar`.
Disconnect deletes the link and the copy: both databases write over what they delete and empty their write-ahead log.
When the copy will not let go of a calendar, because the disk is full for example, the whole file is deleted and the
next looks bring the other calendars back.

## The welcome line

`facts(events, now, tz, hours)` gives the welcome line the first meeting still ahead today that blocks the time
("Design review at 10:00") and up to three things due within 48 hours ("Lab report is due tomorrow at 08:00", "Lab
report is due today at midnight"). The words are in `share/voice/lines.toml` and the order in `greet.py`;
[Bombadil's voice](architecture/voice.md) has both. The copy is given 0.6 seconds, and the line goes without it when it
does not answer. On a machine whose time zone was never set, what would name an hour is left out (`hours` is False):
the meeting, and what is due at a time today or tomorrow. A title that ends in "is due" itself is not said to be due
twice.

## Not built yet

- **A hidden calendar in the card.** A calendar that hides its link has a row that opens its page, or its page opens at
  once when it is the only one; its day is not read off that page into the card.
- **A Teams link the file does not carry.** A call is found in the event's own fields, its place, its page's address and
  its notes. Where a calendar file leaves the Teams link out, the meeting has no Join, and the link is not looked up
  anywhere else.
- **A brief that is made ready.** Brief me asks the agent, which reads the invitation with its tool. The attached
  document in five lines and last week's open actions, which the design has, are not collected for it.
- **A far guest's time** beside the time of the meeting.
- **"1 new"**, the count in place of the words while the screen is shared.
- **The calendar's own reminder** being turned off in setup. A calendar app that reminds goes on doing so.
- **What a routine did** as a fact of the welcome line. The Away card says it when the person is back
  ([Autopilot](architecture/autopilot.md#a-routines-run)).
- **Pages for iCloud, Canvas and Moodle** in the walk. Their links are taken with Another.

## What nobody has checked against the real services

Checked on 2026-12-25. The tests run against imitations, and one public Google holiday calendar was fetched and read
with the real driver. These have not been tried:

- **A private link of a real account**, from Google, Microsoft, iCloud, Canvas or Moodle. The reader is tested on the
  files in `tests/fixtures/calendar/`, which are modelled on what these services write and hold nobody's calendar.
- **The settings pages of the walk.** The words on the buttons, the addresses of the pages and what a page with a
  hidden link looks like are from memory, in English, and tested against `tests/browserd_fakes/calendar_pages.py`. The
  link is found by its shape, whatever the page's language. The shapes of the other services' links, and which part of
  each is the key, are from memory too.
- **The buttons of Meet, Teams, Zoom, Webex and Jitsi**, whose words are from memory too. Where the words are not
  found the pointer does not appear and the call is open all the same.
- **The addresses of calls.** The paths of Webex's meeting links, and that Teams moves calls to
  `teams.cloud.microsoft`, are from memory.
- **The window under Hyprland.** The class of a call's window was seen on a real Chromium under a headless sway, and so
  was that Chromium gives a window its title before the window opens, and that a page's floating window has the page's
  title without Chromium's name. The window rules and the bringing back were not tried on a running Hyprland. The rule
  `page-floats` uses Hyprland's prefix `negative:`, which is from memory.
- **The page of an event at Google.** Its address is made from the event's id and the calendar's. The id of an
  occurrence, also in a series that was split with "this and following events", follows public reports of what Google's
  API answers. That the page opens was not tried, nor whether the full address of a gmail.com calendar is accepted
  there, nor a split series of all-day events.
- **The words of Moodle, Apple and Exchange.** What Moodle puts behind a name (is due, closes, opens, should be
  completed), and `invalid:nomail` for a guest whose address Apple or Exchange does not know, are from memory.
- **The line before a meeting on an installed machine.** The tests go from the copy to the notice through a real agentd,
  with stand-ins for the connection service and for systemd. The desktop test has the real connection service on its
  sample calendar, and no systemd. That systemd fires a time that went by while the lid was closed was not tried with
  it.
- **The service under systemd with a calendar**: the limits of its unit, and the kernel taking the reader first.
