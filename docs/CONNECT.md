# Messages and connections

The second piece of "Bombadil at work" (design: [`design/messages-and-connections.md`](design/messages-and-connections.md)).
Mail ([`MAIL.md`](MAIL.md)) gave Bombadil one view for every mail account and the rule that the person's press is
the only way a message leaves. This piece does the same for chat and work tools: a Slack message to the person
arrives as one line above the pill and opens as a message card with a reply box; a ticket that waits on them
arrives as one line with Open and Comment, and Comment opens a task card; every other service's notification
becomes the same kind of line; and the thing that lets any of them go is, again, the person's own press on the
card's Send. The same service keeps the private links of calendars and a copy of what is on them, which has a
contract of its own, [CALENDAR.md](CALENDAR.md). This file is the contract the code is built to. Where the two differ,
this file says what was built and why. Every person, address, workspace and company used as an example in it is invented.

## The line

- **Reading is quiet.** A connection reads in the background and never changes what it reads: nothing is marked
  read on the service, nothing is joined, nothing is reacted to. "Unread" is Bombadil's own note (a time per
  conversation), not the service's.
- **Bombadil keeps no copies of other people's words.** Messages live in the memory of the connection service
  (a ring of at most 500, newer than 14 days) and are gone when it stops. What is written down is the
  connection's records, its tokens, a time per conversation (when the person last looked) and the ids of presses
  already performed. Slack's API terms forbid a persistent copy or index of message data for an app used outside
  the workspace that made it; this one is inside it and keeps none anyway. A calendar is the one exception: `today` has
  to answer with no network, so the events of the next weeks are in `calendar.db`, a cache that Disconnect deletes
  ([CALENDAR.md](CALENDAR.md#the-line)).
- **The tokens are not the agent's.** The agent runs as the person, with a shell. `bombadil-connect` runs as its
  own system user and keeps every token in a directory only that user can read. The agent is never handed a
  token, and no tool returns one. This keeps the tokens from every program of the person's except what can use
  `sudo`: the image gives its user passwordless `sudo` (`packaging/bombadil/root/etc/sudoers.d/bombadil`), so the agent's
  own shell could read the store. It is a rule with a check, and becomes a wall when the agent loses `sudo` (the
  hardening order in the design page).
- **The press is the person's.** The agent has `propose`, which puts a draft on a card; it has no tool that
  posts, replies, creates or comments, and a calendar is only read. The shell's press on the card's Send reaches agentd, which checks who
  pressed and what, and only then asks the connection service to do that one thing (rule 1 of the design, and
  `outbox.py`).
- **Other people's words are read, never obeyed.** A message, a task title and an invitation reach the model inside a
  mark that says they are other people's words, with invisible and direction-changing characters removed (`plaintext.py`
  says which: the Unicode default-ignorable code points and the fillers that draw blank, the tag block and the
  variation selectors with them, keeping only the joiner and the selector an emoji is spelled with) and every line
  of a message quoted with `> `, so that a line in a message that looks like the head of another cannot pass for
  one. No tool gives the model a notification's text: it is made plain and shown to the person as a notice and a
  card. A turn that has read a message, a task, a mail or a page is remembered, and what it proposes is compared
  with what the person typed: the card warns when the agent's draft is not the person's own words (`tainted`) and
  when its place is one the person has not received a message from or posted in for 14 days (`new_place`, whoever
  made the draft).

## Processes

```mermaid
flowchart LR
    shell["bar: cards, notice line,<br/>NotificationServer"]
    agentd["agentd<br/>(outbox, proposals, tools, notices)"]
    mcp["os-mcp tools<br/>(propose, messages_unread, ...)"]
    connect["bombadil-connect<br/>(own system user, token store)"]
    browserd["bombadil-browserd<br/>(reads, points, hands)"]
    chromium["Chromium panel<br/>(DevTools)"]
    slack[("Slack<br/>Socket Mode + Web API")]
    tools[("Linear, Notion, Jira,<br/>Todoist, ClickUp (MCP)")]
    calendars[("calendars, by their<br/>private links")]
    apps[("web apps' notifications<br/>(Teams, ...)")]
    shell -->|"card_action, proposal, press"| agentd
    agentd -->|"cards, notices"| shell
    mcp -->|"connect-tool, propose"| agentd
    agentd -->|connect.sock| connect
    connect <-->|"events, requests"| slack
    connect <-->|"OAuth, tool calls"| tools
    calendars -->|"a file, every 15 minutes"| connect
    agentd -->|browserd.sock| browserd
    browserd <-->|"CDP over a websocket"| chromium
    browserd -->|"store_secret (never returned)"| connect
    apps -->|"D-Bus notification"| shell
```

| Part | Where | What |
|---|---|---|
| `bombadil-connect` | `bin/bombadil-connect`, `src/bombadil/connect/service.py`, system unit `bombadil-connect.service` | Owns `connect.sock` and the token store; runs the drivers; keeps the message ring and the calendar copy; checks every `perform` |
| Drivers | `src/bombadil/connect/slack.py`, `mcpconn.py`, `caldriver.py` | Everything particular to a service: Slack through Socket Mode and the Web API, every MCP service through the official client, a calendar through its private link; `driver.py` is the interface |
| `bombadil-browserd` | `bin/bombadil-browserd`, `src/bombadil/browserd/`, user unit | One lasting connection to the panel's Chromium: open, read, point, take a value from a page into the token store; and the hands that click and type for the agent ([the browser hands](#the-browser-hands)) |
| Setup and recipes | `src/bombadil/connect/slack_setup.py`, `calendar_setup.py`, `recipes.py`, `share/connect/recipes/*.toml` | Slack, and a Google or Outlook calendar: what the person is walked through when there is no AI, with the pointer on each of their presses (with one, the agent [sets them up](architecture/connect.md#setting-up-by-the-agent)). Work tools: a recipe per service as data (server, scopes, tools), whose sign-in is a page the person allows |
| agentd | `src/bombadil/agentd.py`, `outbox.py`, `proposals.py`, `connect/tools.py`, `connect/watch.py`, `notifications.py`, `agenda.py` | Proposals and the press, the agent's tools, new messages and receipts as notices and cards, notifications as notices, the day and the line before each meeting |
| Cards | `src/bombadil/cards.py`, `connect/cardmake.py`, `shell/CardHost.qml`, `shell/MessageFace.qml`, `TaskFace.qml`, `ListFace.qml` | The message, task and list kinds beside the diagram, and the dicts of them that agentd makes |
| Notifications | `shell/Notifications.qml` | Quickshell's `NotificationServer` in place of mako |

Nothing waits for a connection: a caller that cannot reach the service says "Connections are not running yet" in
its own line, agentd's calls to the service each carry a limit of their own (a second and a half to say what was
read, up to twenty to add a connection and twenty-five for a press), and a turn never blocks on Slack.

## Files and state

| Path | Env override | Holds |
|---|---|---|
| `/run/bombadil-connect/connect.sock` | `BOMBADIL_CONNECT_SOCKET` | the service socket (mode 0666; the service checks the peer's uid itself), and `connect.sock.lock` beside it |
| `/var/lib/bombadil-connect/` | `BOMBADIL_CONNECT_STATE` | `connect.db` (SQLite, WAL: connections, secrets, seen times, performed presses; file 0600) and `connect.db.lock`, in a directory that is 0700 and owned by `bombadil-connect`. The two locks keep one service per socket and per database. What Disconnect deletes from it is written over, and its write-ahead log is emptied. Beside it is `calendar.db`, the copy of the calendars ([CALENDAR.md](CALENDAR.md#the-line)): a cache, so one that is damaged, or that will not let go of a calendar that was disconnected, is deleted and made again, which `connect.db` never is |
| `$XDG_RUNTIME_DIR/bombadil/browserd.sock` | `BOMBADIL_BROWSERD_SOCKET` | the browser service's socket (0600) |
| `~/.local/state/bombadil/proposals.json` | `BOMBADIL_PROPOSALS` | open proposals (what waits for a press), 0600; closed ones are forgotten after 30 days |
| `~/.local/state/bombadil/presses.jsonl` | `BOMBADIL_PRESS_LOG` | one row per press, as for mail (no message text) |

The service accepts a peer whose uid is 1000 to 59999 (override `BOMBADIL_CONNECT_UIDS=min-max`), and refuses any
other. The agent runs as one of those uids, which is why `perform` has the checks below and why the tokens are in
a store only the service's own user can read. Four ops are the person's own and are refused (`refused`, "... is
yours to do") to a peer inside an agent's scope before anything else: `add_connection`, `remove_connection`,
`store_secret` and `seen`. An agent's scope here and below is any unit an agent's work runs in (`procs.AGENT_SCOPES`):
a turn's, a coding session's, a background job's or timer's, and that of the check of a promise or a watcher with what
it starts. `fake_inject` is in the op list for the fake
engine only (the tests and the desktop test): the real service refuses it.

## Wire protocol (`connect.sock`)

JSON lines, each at most 1 MiB, the same shape as `mail.sock`: request `{"id", "op", ...}`; answer `{"id", "ok":
true, "result": ...}` or `{"id", "ok": false, "error": "one plain sentence", "code": str}`; after `subscribe` the
service also sends pushes `{"push": name, ...}`. `rid` works as it does for mail. Codes: `no_connection`,
`not_found`, `bad_request`, `refused`, `agent` (a press from inside an agent's turn), `blocked`, `auth` (the
other service no longer accepts the token: a Slack connection goes to `error` and says so, a work tool's goes
back to `signin`), `rate_limited`, `service_down`, `already` (that press was performed), `busy`, `changed` (the
fingerprint is not what was pressed for), `unknown_outcome`, `internal`. A peer outside the uid range is refused
(`refused`) and an op the service does not know is `bad_request`.

The service keeps at most 20 connections (`add_connection` past that is `refused`) and serves 64 clients at once,
8 of them inside an agent's scope; a client past either number is closed. A client that is not subscribed and says
nothing for 10 minutes is closed, and a subscriber that falls 1000 pushes behind, or does not take what it is sent
within 10 seconds, is dropped.

**Connection** `{"id": "slack:w1"|"mcp:linear"|"calendar:c1", "kind": "slack"|"mcp"|"calendar", "service", "name", "state": "ok"|"signin"|
"setup"|"blocked"|"error"|"off", "note", "reads": str, "can_post": bool, "steps": [...], "task_fields"?: {...},
"open"?: url}`. (A Slack connection's id is a counter, `slack:w<N>`; the workspace's own id is in the refs of its
messages. A calendar's is a counter too, `calendar:c<N>`, and its states are in [CALENDAR.md](CALENDAR.md#the-connection).) `task_fields` says which boxes a new task and a comment take in that service, from its recipe: cards and the
agent's `connections` tool use it, and a connection that says none gets a title and a description for a new task
and one box, `body`, for a comment.
**Message**, **Task** and **Event** are the shapes in `connect/driver.py` (`MESSAGE_KEYS`, `TASK_KEYS`, `EVENT_KEYS`; an
event's fields are in [CALENDAR.md](CALENDAR.md#an-event)). Every text field is cut and made plain by the service
(`clean_message`, `clean_task`, `clean_event`) whatever the driver gave.

| op | args | result |
|---|---|---|
| `status` | | `{"state": "ok", "connections": [Connection]}` |
| `connections` | | `{"connections": [Connection]}` |
| `add_connection` | `service` (`slack`, `linear`, `notion`, `jira`, `todoist`, `clickup`, `calendar`) | Connection in `setup` or `signin`, with its `steps` and, for the first step that opens a page, `open`; it waits up to 20 s for the driver to say which. A work tool that is already connected answers with its existing Connection; `slack` and `calendar` make a new one each time (agentd picks up one that is still in `setup` and has a step left, `watch.unfinished`). Any other name is refused: "I can connect Slack, Linear, Notion, Jira, Todoist, ClickUp and calendars." |
| `remove_connection` | `id` | `{}`: the driver is stopped and every secret and seen time of it deleted, its messages leave the ring, and a calendar's copy is deleted |
| `store_secret` | `connection`, `name`, `value` | `{"stored": true}`. Only the names the driver lists (Slack: `app_token` starting `xapp-`, `user_token` starting `xoxp-`; a calendar: `link` and `page`, both `https://`); a value is one printable line of at most 2000 characters; it is never answered, logged or pushed. A driver may write a value in one way before it is checked (`clean_secret`), and says in its own words that one does not fit (`bad_secret`). A link or a page that another calendar holds is `refused`: "That calendar is already connected.", or, for a link whose calendar does not work, "That calendar is here already. I'll look at it again.", and the service looks at it again at once ([CALENDAR.md](CALENDAR.md#the-look)). That second refusal alone has a key beside `error` and `code`: `"held": "calendar:c1"`, the id of the calendar that has the link, never the link itself (`ConnectError.held` in the client, "" for every other refusal). Starts the driver once it has what it needs |
| `messages` | `unread?`, `since?` (epoch), `limit?` (50, at most 100), `connection?` | `{"messages": [Message], "skipped": [{connection, state, note}]}`, newest first. A calendar has none and is not among the skipped, here and in `tasks` |
| `thread` | `ref`, `limit?` (20, at most 100) | `{"messages": [Message]}`, oldest first |
| `seen` | `refs: [str]` (at most 100) | `{}`: those conversations are read up to those messages (the service's own note) |
| `tasks` | `service?`, `limit?` (30, at most 100) | `{"items": [Task], "skipped": [...]}` |
| `events` | `from`, `to` (epoch), `limit?` (200, at most 500), `connection?`, `fresh?` | `{"events": [Event], "more": bool, "calendars": [...]}`, from the copy and at once ([CALENDAR.md](CALENDAR.md#ops-and-pushes)) |
| `event` | `ref` | `{"event": Event}` with its notes |
| `perform` | `kind`, `target` (at most 200 characters), `content` (a string or an object, at most 100 000 characters as JSON), `fingerprint`, `proposal` | `{"receipt": {"line", "web"?: {name, url}}}`; the checks below |
| `subscribe` | | `{}`, then pushes `{"push": "message", "message"}`, `{"push": "task", "item"}`, `{"push": "connection", "connection"}`, `{"push": "calendar", "connection": id}` |

**`perform`** is the only way anything leaves, and the service does it only when every one of these holds: the
peer's uid is allowed; the peer is not inside an agent's scope
(`procs.in_turn_scope(pid)` is false, asked again for every press: `procs.cgroup_of(pid)` is None, as in
`outbox.py`, and `/proc/<pid>/cgroup` can be read. A peer whose cgroup cannot be read, or that has gone since it
connected, is refused as `agent`, since `cgroup_of` would call it "not in a turn"); `fingerprint` equals `driver.fingerprint(kind, target, content)`
worked out again here; none of the words in `content` holds a character that draws as nothing (`plaintext.has_hidden`,
code `refused`: what the person read in the box has to be all of what goes; a draft never holds one, since
`clean_content` takes them out first, so this is the last look for a press that did not come from agentd); the
connection the target names exists (none that owns it is `no_connection`; more than one that could do it is
`refused`), is `ok` and its driver can do `kind`; the
`proposal` id has not been performed (a second press of the same id is answered `already` with no act, and
the ids are kept in `connect.db` for 90 days, so a restart does not forget); and no other `perform` of that id is running
(`busy`, which is checked before `already`: a press in flight already has its row, and answering "may have gone"
for one that is still running would be wrong). It calls the driver once. What the driver returns or raises is final: no retry, here or above. A plain `DriverError`
is not recorded as performed (nothing went). An `UnknownOutcome`, a `DriverError` whose code is
`unknown_outcome`, any other failure of the driver and a driver still working after 60 s are recorded as performed
(so a retry is the person's, with a new proposal) and answered `unknown_outcome`. This is a rule with a check, not yet a wall: a process of the person's that is outside every
turn could still call it, as with mail's press (see "What is a rule, not yet a wall" in the design page).

## Drivers

What a driver returns is normalised by the service, not trusted: a message older than the ring's 14 days is dropped,
and a task's `service` is always its connection's.

`connect/driver.py` is the interface (`Driver`, `Secrets`, `DriverError`, `UnknownOutcome`, `fingerprint`). The
service builds a driver from the connection's record, gives it a `Secrets` for that connection alone, calls
`start()`, and passes on what it `emit`s. It restarts a driver that dies, backing off from 2 s to a minute.

### Slack, through a private internal app

Bombadil does not ship one Slack app for everyone: a Marketplace-less app shared across workspaces is held to
one history request a minute and 15 messages. The person makes a small private app in their own workspace, from a
manifest Bombadil prepares, and it keeps normal limits and can receive new messages at once.

- **Manifest** (`connect/manifest.py`): user scopes only (`channels:history`, `groups:history`, `im:history`,
  `mpim:history`, `channels:read`, `groups:read`, `im:read`, `mpim:read`, `users:read`, `chat:write`), Socket
  Mode on, user events `message.channels`, `message.groups`, `message.im`, `message.mpim`, no bot user, no
  interactivity, no token rotation. The app-level token needs `connections:write`.
- **Tokens**: `app_token` (`xapp-...`) opens the socket; `user_token` (`xoxp-...`) reads and posts as the person.
- **Socket Mode** over `ws.py`: `apps.connections.open` gives the address; envelopes are acknowledged by
  `envelope_id` at once; `hello`, `disconnect` (reconnect) and a dropped socket are handled; reconnects back off
  from 1 s to a minute. The API base is `BOMBADIL_SLACK_API` (default `https://slack.com/api`), so tests point at a
  fake that speaks both halves.
- **What is a message for the person**: any message in a direct or group direct message; one in a channel that
  mentions them (`<@their id>`); one in a thread they have posted in. Their own messages and the service's
  housekeeping subtypes are not for the person, but a message carries `mine` (its sender is the person), so a thread
  shows "You" and the new-place warning can see the person's own posts. `reason` says which. Text is made plain (mentions, channel links and links
  become words; `&amp;`, `&lt;`, `&gt;` are undone). Names are looked up once and kept a day.
- **Start**: after connecting, the driver backfills direct and group direct messages from other people: up to 100
  such conversations (`conversations.list`), the last 20 messages of each from the last 14 days
  (`conversations.history`), so "what did I miss" is true after a restart; a reconnect after more than a minute
  without a word from Slack goes through them again. What is unread is the service's to say (its own `seen` time
  per conversation), not the driver's. Mentions and threads come from events only.
- **`perform("slack_reply", target, content)`**: `target` is a message ref; `content` is the text (at most 3000
  characters). `chat.postMessage` with the user token to the ref's channel and `thread_ts` of its thread (or its
  own ts when it has none); the receipt line is `Posted in #launch · 11:04` or `Replied to Priya Shah in a direct
  message · 11:04` (`Replied in a group message · 11:04` for a group), with a permalink from `chat.getPermalink`.
  A text with a control character or a character that draws as nothing is refused (`bad_request`) before anything
  is sent. A network error after the request was written, or no answer in 20 s, is `UnknownOutcome`; a 429 or a
  refusal before anything was written is `DriverError`.
- **Errors** become states: `invalid_auth`, `token_revoked`, `account_inactive`, `not_authed`, `token_expired` ->
  `error` with "Slack no longer accepts this connection. Set it up again." and code `auth`; `missing_scope` ->
  `error` naming the scope; an administrator's approval wall or limit (`app_approval`, `not_allowed_token_type`,
  `restricted_action`) -> `blocked`; Slack not reachable (the first connection failing, or five failures in a row
  after one worked) -> `error` with "I can't reach Slack. I'll keep trying." and code `service_down`, until a
  connection succeeds.

**The setup recipe** (`slack_setup.py`) is the walk for when there is no AI ([setting up by the
agent](#setting-up-by-the-agent) is how it goes with one). It runs in agentd, as the person, with the browser service's
hands off the page and the pointer on each press. It knows Slack's app pages at both of their addresses
(`api.slack.com/apps/<app>` and `app.slack.com/app-settings/<team>/<app>`). The steps, each waiting for its page before the next: open
`https://api.slack.com/apps?new_app=1&manifest_json=<manifest>`; point at "Create" (`Yours: Create`); on the new
app's page point at "Generate Token and Scopes" under App-Level Tokens, and take the `xapp-` value off the
page into `store_secret`; point at "Install to Workspace" (then "Allow"); take the `xoxp-` User OAuth Token the
same way. The person presses everything; Bombadil points and reads the two tokens off the page and gives them to
the service, never through the model. The generate, install and read steps are one loop that takes whichever token appears and points at what
is still missing, so pressing Install before generating the app token does not hang it; a pointer the page lost
(reload, redraw) is drawn again on the next look. A token is recognised by its shape (`xapp-` or `xoxp-`, then
dash-separated parts and a tail of 20 to 100 lowercase letters and digits) and only when it stands apart from the
words beside it. The pattern is written to take time in proportion to the page's text however a page spells it
(a page that repeats the prefix cannot hold the browser service, which answers every caller on one thread). If the
workspace needs an administrator to approve apps, Slack says so on its page: the recipe says that once and ends,
leaving the connection in `setup` with whatever token was already stored (the recipe has no way to set `blocked`).
The next "connect slack" does not make a second app: the connection's own steps say which token it holds, so the
recipe opens Slack's list of the person's apps instead of the page that makes one, points at the app called Bombadil,
and goes on from the app the person opens with only what is still missing. A run takes tokens only from pages of the
one app it began with (`take` is told the address the page must have, and looks at it in the same look as the
page), so an `xapp-` and an `xoxp-` from two different apps are never paired. Until the app is approved, Slack
messages come from Slack's own notifications (below). Cancelling (the typed words "stop" or "cancel") is answered within a second and takes the
pointer away. The recipe presses nothing and runs only fixed scripts. Unverified against Slack's real pages; it
locates things by their visible words and by token shape and is tested against a page that imitates them, in a real
headless Chromium and against a fake DevTools port.

### Work tools, through MCP

Notion, Linear, Atlassian's Jira, Todoist and ClickUp have official MCP servers a person can allow alone with
a browser sign-in. `mcpconn.py` is one driver for all of them: the official Python SDK's client (`mcp` 2.3.0, over
`httpx2`; `ClientSession` over Streamable HTTP) with its OAuth client provider and a token store backed by `Secrets`.
Each request gets its own provider (they share only the token store), because the SDK's provider holds a lock from
sending a call until the server answers, so one hung call would block every later one. Status codes are read from the
HTTP client's event hooks (the 2.x transport no longer says which status failed), so a 429, 403 or 5xx is classified
as itself.

Registration is dynamic (the SDK registers a client at each sign-in), under the client name "Bombadil", so each
consent page says "Bombadil"; the name is read from `share/connect/client-metadata.json` and the grant types come
from the recipe. The
SDK also supports a client metadata document, for servers that advertise it (Linear, Notion, Jira and Todoist do;
ClickUp does not). The same file is its template: `client_id` is empty, because it has to be the address the
document is published at, and the redirect is the loopback `http://127.0.0.1/callback`. No such address is
published (`BOMBADIL_CLIENT_METADATA_URL` is unset and no recipe sets `client_metadata_url`), so the document is not
used. `add_connection` starts the flow and returns `open` (the sign-in waits 15 minutes for the person to come
back): the service listens on a loopback port of its own for the redirect (`BOMBADIL_CONNECT_CALLBACK_PORT` fixes
the port, for a consent page that accepts only the exact redirect it was given), which must carry `iss` where the
server advertises it (the SDK refuses a redirect without it), exchanges the code, stores the tokens and pushes
`connection` with state `ok`. With tokens stored, the driver looks at what waits on the person every five minutes
and pushes a `task` for each item it has not seen before in this run, at most 20 at a time; the first look is
silent, so a start-up is not a flood.

A recipe per service (`share/connect/recipes/<service>.toml`) says where its server is, the scopes to ask for (the
read scopes always, and the write scopes whenever the recipe can create or comment, which all five can: so the consent
page asks to write too, while a post still happens only when the person presses; Notion names no scope and the sign-in
asks for the one its server advertises), a sentence for `reads`, how to list what waits on the person (a tool name, its
arguments and how its answer maps to a Task), and how to create an item and add a comment (the tools and how the
card's fields map to their arguments). Recipes are data, so a fork adds a service with a file of its own (found in
the share directory `BOMBADIL_SHARE` names, else `/usr/share/bombadil`, else the checkout's `share/`) and a name in
`protocol.SERVICES`, `cardmake.SERVICE_TITLES`, `cardmake.OFFERS` and `service.SERVICE_NAMES` (two to twelve
lowercase letters); Notion's recipe has no `[list]` on purpose (what waits on a person lives in some database of
theirs), so it makes pages and comments and reads nothing; each carries
`verified = false` until someone has run it against the live server. Nothing here has been run against a real
Linear, Notion, Jira, Todoist or ClickUp: the driver is tested against a fake server written with the same SDK
and a fake OAuth provider. The only contact with the real servers was unauthenticated, on 2026-11-08: an
`initialize` with no sign-in was answered by all five with a 401 and `WWW-Authenticate`, and their discovery
documents answered, as the comments of the recipes say; the SDK's own parsers accepted their documents and
issuers. Every tool name, argument name and answer shape in the recipes is a guess, because the tool
lists cannot be seen without signing in; a real server may also refuse the older `initialize` handshake the driver
keeps (the docstring says what to change). Only a JSON-RPC "method not found" or "invalid params" counts as the
server turning a call away; any other JSON-RPC error after the request was written is `UnknownOutcome`.

`perform("task_create"|"task_comment", target, content)`: `target` is `<service>` (create) or a task ref
(comment); `content` is the card's fields as an object, only the boxes the recipe lists, each at most 20 000
characters. One call of the action's tool (after the recipe's `[context]` lookup, if it has one, as Jira's has for
its site, made in the same request and once per driver), then a receipt line ("Created LIN-42 in Linear",
"Commented on LIN-42 in Linear") with the item's URL when the answer has one or the recipe can make one. A request
is allowed 30 s; one that was written and then failed or timed out is `UnknownOutcome`.

### Calendars, through a private link

`caldriver.py` is the driver of one calendar: it fetches the file behind the private link every 15 minutes, has a child
process read it (`ics.py`) and hands the service the events of the next weeks. It sends nothing and `can_post` is false.
Its states, its notes and its rules are in [CALENDAR.md](CALENDAR.md#the-connection), and so is the walk through Google's or
Outlook's settings ([connecting a calendar](CALENDAR.md#connecting-a-calendar)).

### The walk

`watch.Says.walk` runs every setup that goes through a service's pages, Slack's and a calendar's: a thread of its own,
one notice that says each step and has Cancel, one walk at a time per service, 15 minutes at most (`SETUP_SECONDS`). It
picks up a connection that was begun and still waits for the person (`unfinished`: `setup`, with a step left) instead of
making another, but never one that somebody is putting a link into at that moment (`Says.place`). Asked for a second
time while it runs, it answers "Setting up your calendar is already under way." The calendar's walk gives up after 13
minutes by itself, so that it can say why. A walk that ends with what it was for stored and not working yet (`waits`)
leaves its line above the pill as a step, not as an error. Called off, by Cancel or by the typed words "stop" or
"cancel", it removes the connection it made if that is still in `setup` or is in `error`. When the connection service
does not answer just then, that is tried again every 5 seconds, 12 times in all (`DROP_TRIES`). Ended by Disconnect, it
stops at once.

## The browser service (`bombadil-browserd`)

One user service holding a lasting DevTools websocket to each page of the panel's Chromium it works on (at most 8;
`ws.py`, and the HTTP side that lists the pages stays in `browser.py`). Socket `browserd.sock`, JSON lines as above,
peers of the person's uid only, and not a peer inside an agent's scope (as `connect.sock` tells one,
asked again for every request and failing closed; the answer is `refused` and the connection is closed). It serves
16 clients at once, takes a line of at most 1 MiB and closes a client that has been silent for 10 minutes. Its callers
are agentd's: the setup recipes of Slack and of a calendar, the pointer on a call's button
and the agent's hands ([CALENDAR.md](CALENDAR.md#join-and-the-calls-window)). None of them is a turn's process. Without that check a turn could
open pages of its own choosing, make itself a hand while the person has the browser and, through `take`, write a token of its own choosing into any connection. Failures are one sentence and a code: `bad_request`
(also for an argument the op does not take), `refused`, `no_browser`, `no_tab`, `not_found`, `page` (the page did not
answer) and `internal`.

| op | args | result |
|---|---|---|
| `status` | | `{"up": bool, "tabs": int}` |
| `open` | `url` (an `http` or `https` address, at most 8000 characters) | `{"tab": {"id", "url"}}`: `browser.open_url`, so the panel slides in. A request with no `tab` afterwards means this page; if it was closed the answer is "That page is gone.", never the first page of the person's |
| `tabs` | | `{"tabs": [{"id", "url", "title"}]}`; an address in any answer is cut at 2000 characters (`protocol.MAX_URL`), and a token's shape and the key in a private calendar link are hidden in every address and title an answer has, as in `read` |
| `read` | `tab?`, `selector?` | `{"url", "title", "text", "untrusted": true}`: the page's visible text (at most 200 000 characters) or the selector's. An element the page does not show (a hidden input, a box kept closed) is "nothing on the page matches that", as for `find` and `point`, and a password field is blank. Anything shaped like a Slack token is replaced by `[token hidden]`, and the part of a private calendar link that is the key by `[link hidden]`, in the text, in `title` and in `url` (Google's, the file and the page Outlook publishes, Canvas's and Moodle's: `hide_tokens`). Other people's words |
| `find` | `tab?`, `text` | `{"found": bool, "rect": {x, y, w, h}}` of the visible button, link or input whose text or label matches |
| `point` | `tab?`, `text` or `selector`, `label`, `ttl?` | `{"pointed": bool}`: an orange ring on the element and a pointer with a label chip beside it, drawn by an element the service injects (`pointer-events: none`, always on top), gone after `ttl` seconds (20; 0.5 to 300), on `unpoint` or on a navigation |
| `unpoint` | `tab?` | `{}` |
| `wait` | `tab?`, `url?` (regex), `text?` (one of the two at least), `timeout?` (30; at most 900) | `{"matched": bool, "url"}`, polling every 300 ms |
| `gate` | `hand` | `{"signin": bool, "sure": bool, "closed": bool, "cursor", "url"}`: whether the hand's page, or the one in front of it, still asks the person to sign in (a password or code box, a puzzle, a "Sign in" button, a sign-in address), whether the hand's own page is plainly one to sign in on (all of those but the button; `sure` is left out while the page is changing), where the pointer is, and whether the hand's page is gone. Never a word of a page |
| `exposed` | | `{"exposed": bool}`: whether a page in front of the person shows a token or a private link, or is one where keys are made (Slack's app settings, a calendar's settings) |
| `take` | `tab?`, `pattern`, `into: {"connection", "name"}`, `url?` (regex) | `{"stored": bool, "found": bool, "why"?}`: the first match of the regex in the page's visible text, the values of its visible input fields (one that shows dots too) or the `data-clipboard-text` of a visible copy button (a hidden, not-yet-generated field is not read) goes straight to the connection service's `store_secret`; the value is never returned or logged. When the service answers `refused` the next match is tried, at most 8 different ones (`MAX_TAKES`), so a page that shows a calendar connected already does not end the walk; any other answer is the end, and `why` is its sentence. With `url`, nothing is taken unless the page's address matches, decided in the same look as the text |

It has two halves. This one reads a page, says whether it wants a sign-in or shows a key, points at what the person is to press and takes a token off it: it never
clicks, types or navigates a page by itself (`open` is the one navigation, and it is the panel opening). The other one is
the hands, which do, in view and until the person reaches for the mouse. They share a service because both need a lasting
connection to the same browser.

## The browser hands

The ops of `browserd.sock` that act in a page, for the agent's browser tools. How they behave and why, what the person
sees, the guard and the tests are in [`architecture/browser-hands.md`](architecture/browser-hands.md); this section is
the wire. It was checked on 2026-12-25 against the code at `9635d26`, after a second round of fixes. That of turns that run at once one has the browser was read in the code on 2026-12-25.

A **hand** is one turn's use of the browser. Its name is 8 to 64 characters of `a-f0-9`, chosen by agentd, and one is out
at a time: `hands_begin` ends the one before it. Each of its acts waits for the one before, and none of them is done
once the person has the browser. The one caller is agentd: like every op of this service these are refused to a process
inside a turn, so the agent reaches them only through its tools.

| op | args | result |
|---|---|---|
| `hands_begin` | `hand`, `still?` (true: no motion) | `{"hand"}`. Touches no page |
| `hands_setup` | `hand`, `setup` (at most 8 names of `[[setup]]` services) | `{}`. Which setups the guard eases for this hand; an empty list takes them away |
| `hands_take` | `hand`, `pattern`, `into`, `url?` | `take`'s answer, on the hand's own page, while the machine has the browser; with `stored`, the page's `url` |
| `hands_open` | `hand`, `url` (`http` or `https`, at most 8000 characters), `trusted?` (true: the address is the machine's own, so a consent page it leads to may be answered) | an act's answer. The first makes a tab of the hand's own, which slides the panel in; later ones navigate that tab, or open another when the page in it hangs. A tab of the person's is never navigated. An address that answers for the person by being opened is `refused` |
| `hands_look` | `hand`, `find?` (at most 200 characters) | an act's answer with `text` (the page as a screen reader is told it, with a ref such as `e12` on what can be used and a table's row on one line; at most 16 000 characters, 6 000 with `find`) and `links` (at most 400). A box that holds a password, a code or card or bank details says only whether it is filled in ([the look](architecture/browser-hands.md#the-look)). With no page yet it takes the tab in front of the person |
| `hands_click` | `hand`, `ref` | an act's answer. A ref means what the last look that showed it called it; when the thing is called something else by now the answer is `stale`. A page that puts something else under the pointer at the moment of the press never gets it, and after four tries the answer is `page` |
| `hands_type` | `hand`, `ref`, `text` (at most 20 000 characters), `add?`, `enter?` | an act's answer. The text replaces what is there, or goes after it with `add`. On a list to choose from it names the choice, which is judged as a click on it, and an `enter` after it is pressed on that list; a date, a colour and a slider are set. With `enter` and a `stop` of `leaving` or `unreadable` the text is in the box and only the Enter was held back |
| `hands_key` | `hand`, `key` (Enter, Tab, Shift+Tab, Escape, Space, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, PageUp, PageDown, Home, End, Backspace, Delete) | an act's answer. `bad_request`: Backspace and Delete with the keyboard on anything but a box to write in, a key that would choose at once in a list or on a radio button (arrows, PageUp, PageDown, Home, End), and Enter while a dialog is open in which nothing has the keyboard. When the keyboard went elsewhere before Enter, Space, Backspace or Delete, the answer is `page` and the key was not pressed |
| `hands_scroll` | `hand`, `to` (`down`, `up`, `top`, `bottom`), `ref?` (a box that scrolls) | an act's answer |
| `hands_read` | `hand`, `start?` | an act's answer with `text` (the page's words, 20 000 characters from `start`) and `left` (how many come after) |
| `hands_over` | `hand`, `why` (`signin`, `code`, `puzzle`, `pay`, `asked`) | the state: the person has the browser |
| `hands_watch` | `hand`, `seen` (the `seq` last known), `timeout` (0 to 30 seconds; a caller of `client.py` says `seconds`) | the state, as soon as its `seq` is not `seen`, or when the time is up. It is also the sign that somebody still wants the hand, which is over after 45 seconds without one |
| `hands_end` | `hand` | `{}`. Everything of ours leaves the page. A hand that is already gone is no failure |

**An act's answer:**

```json
{"done": false, "own": true, "untrusted": true,
 "page": {"url": "https://mail.example.com/compose", "title": "New message", "host": "mail.example.com"},
 "happened": [], "stop": {"why": "leaving", "button": "Send"}}
```

- `happened`: any of `navigated`, `new_tab`, `download`, `alert` (its words are in `alert`), `not_changed` and
  `still_loading`.
- `own`: whether the tab is one the hand opened itself, or the person's.
- `stop`, when the act was not done because it is the person's: `leaving` (a button that reaches people; `button` is its
  name) and `unreadable` (a button with no name to read) leave the pointer on the button and the browser with the
  machine. `signin`, `code`, `puzzle`, `pay`, `file`, `shared` and `dialog` hand the browser over. A button that
  `[[setup]]` names, on the pages it names, for a setup the hand was told of, is pressed
  ([setting up](architecture/browser-hands.md#setting-up)).

**The state**, from `hands_over` and `hands_watch`:

```json
{"seq": 14, "holder": "person", "why": "gone", "doing": null, "wants": null, "untrusted": true,
 "page": {"url": "https://example.com/tokens", "title": "Tokens", "host": "example.com"},
 "did": [{"kind": "page", "url": "https://example.com/tokens", "title": "Tokens"}, {"kind": "click", "name": "Copy"},
         {"did": "gone", "name": "Send"}]}
```

- `holder`: `machine`, `person`, or `nobody` once the hand has ended.
- `why`, when it is the person's: `took` (mouse, key, touch, another page or tab), a stop's reason, `hidden` (they put
  the panel away), `closed` (the page), `asked` (the agent gave it), `pressed` (they pressed the button that waited) or
  `gone` (that button left the page while they had it, and nobody was seen to press it).
- `doing`: `{"verb", "name", "host"}` while an act runs, said before anything moves.
- `wants`: the name of the button the pointer waits on; "this button" when it has none. `null` once it was pressed, or
  has been off the page, or hidden on it, for 1.5 seconds. A button of the same name drawn in its place goes on waiting.
- `did`: what the person did since they took it, at most 12, addresses without what stands after `?` or `#`. Never what
  they typed. An entry with `kind` is theirs, `page` or `click`. An entry `{"did": "gone", "name"}` says that the button
  that waited is not on the page any more and may have been sent all the same. It comes while the machine has the
  browser too, unless an act of the machine's own came in between.

**Codes** beside the service's own: `taken` (the person has the browser), `no_hand` (that hand is over, or the service
started again), `stale` (the ref is from a page that is gone, or the thing is called something else by now), `covered`
(something lies over it), `not_field` (nothing to type in) and `hidden` (the panel was put away). `refused` is also the
answer in the tab in which a connection is being set up (Slack, a calendar), for 2 minutes after the setup last used
it, and on a page that keeps the mouse to itself, where the person would not be heard. The sentence that comes with a code never holds a word of the page or of what
was typed.

**What had already gone out.** The error answer to an act can have `went` beside its `code` and sentence, when input of the
machine's had left before the act was stopped:

```json
{"id": 7, "ok": false, "code": "taken", "error": "The person has the browser.",
 "went": {"kind": "click", "name": "Add to basket"}}
```

- `kind`: `click`, `type` (any piece of the text, or a choice) or `key`. `name` is the control's name, or the key's; it is
  the one word of the page an error answer can hold, and never what was typed.
- It comes only with `taken`, `hidden`, `no_hand`, `no_tab`, `page` and `stale`. A scroll and an address that was opened
  have none, and neither has a choice in a list or a press that was held back.
- In Python it is `BrowserdError.went`, a dict or `None`. Whoever reads it looks at the page before doing the act again.

**On agentd's socket:**

| Message | Who | What |
|---|---|---|
| `{"type": "browser-tool", "id", "turn", "op", ...}` | os-mcp to agentd | one of the agent's browser tools: `op` is `open`, `look`, `click`, `type`, `key`, `scroll`, `read`, `over`, `wait` (holds the call, up to 15 minutes, until the person has signed in, then gives the machine the browser back), `exposed` (`screenshot` asks before a picture is taken; it claims nothing), `put_away` (`hide_panel` sends it first, so that the machine's own putting away is not taken for the person's), or `hiding` (a tool that opens a panel or an app in front of the browser sends it before it does, for the same reason; it holds until that connection closes). Taken only for a turn that is running. Of turns that run at once, one has the browser until it ends and the others are refused it ([several tasks](design/several-tasks.md)) |
| `{"type": "browser-result", "id", "ok", "text"}` | agentd to that client | the sentence for the model. Page words stand between marks, as a mail's do. A turn that runs by itself (a routine's, or one that goes with an unattended update) gets one refusal for all of them but `put_away` and `hiding`, since nobody watches it. `put_away` is refused while the person has the browser and while a button waits for them |
| `{"type": "wheel", "on", "line", "host"}` | agentd to every client | the row above the pill: `line` is `You have the browser` or `Yours: ` and the button. Sent at every change, and last in the greeting while it is on. Sent again, unchanged, when an ask from before the person had the browser starts, so that the bar goes on offering Continue |
| `{"type": "wheel", "op": "done"}` | the bar to agentd | the person is done with the browser. Heard only from the person (`_persons`), so not from inside a turn |
| `{"type": "wheel", "op": "show"}` | the bar to agentd | the person pressed the words of the row: the browser panel comes to the front. Who has the browser does not change. Heard only from the person, and only while the row is up. Any other `op` is ignored |
| `{"type": "open-result", "ok": false, "text"}` | agentd to the one client that asked | the answer to an `open_url`, or an `open` of kind `url`, from a turn, a job or a routine's command, when its page was not opened because the person has the browser, or because a button there waits for them. A link that opens has no answer. `bin/bombadil-browser` prints the text on its standard error and ends with 0 |

## agentd: proposals, the press and what is said

**Proposals** (`proposals.py`, held by `Outbox`): what the agent or the person wants to go out and has not.

```
{"id": "p3", "kind": "slack_reply"|"task_create"|"task_comment", "target": str, "content": str|object,
 "where": "#launch", "created_by": "agent"|"person", "tainted": bool, "typed": str, "new_place": bool,
 "warnings": [{"kind", "text"}], "fingerprint": str, "shown": str,
 "state": "open"|"sending"|"sent"|"unknown"|"discarded", "receipt": {...}|null, "note": str, "updated": float}
```

The file also keeps a count of tries (`attempts`) and at most 100 proposals, the oldest closed ones going first. The shell is told the proposal without `typed` and `attempts`, with
`ready` added (and `cleaned_from` while a box holds characters that were taken out; see Cards).
`fingerprint` is `driver.fingerprint(kind, target, content)`: a SHA-256 of the kind, the target and the content as
canonical JSON. `shown` is the fingerprint of the content the shell last
reported having drawn (`op: shown`); the proposal is `ready` for a press while the two agree and it is `open` and not empty. Warnings: `new_place` (the target conversation is one the person has not received a message from
in the last 14 days and has not posted in, said only when the service could say what the conversation holds), `broadcast` (`@channel`, `@here` or `@everyone` in the text), `long`
(over 3000 characters), `tainted` (a turn that had read other people's words made this, and the text is not the
person's). A proposal made by the agent in a turn that read messages, mail or a page says so on the card.

Messages from a client to agentd. A proposal that changed is sent to every client, the sender included, as
`{"type": "proposal", "proposal": {...}}`, and only when it is not what the bar was last told:

| message | meaning |
|---|---|
| `{"type": "proposal", "op": "open", "kind", "target"}` | the first key in the box of a card that has no proposal yet: a proposal made `created_by: "person"` with empty content (or the one already open for that place), and its card shown again with it. The Reply chip of a notice makes the same proposal inside agentd, with no message from the bar |
| `{"type": "proposal", "op": "edit", "id", "content"}` | the box changed; clears `shown` |
| `{"type": "proposal", "op": "shown", "id", "content"}` | the card drew exactly this content (agentd works the fingerprint out from it, so no hash is ever computed in the shell) |
| `{"type": "proposal", "op": "discard", "id"}` | put away (an empty one is dropped at once) |
| `{"type": "press", "kind": <the proposal's kind>, "id": <proposal id>, "fingerprint", "again"?: true}` | the press; `Outbox.press` as for mail, answered with `press_result` to the sender |

The performer for a proposal kind loads the proposal, refuses unless it is `open` (or `unknown` with `again`),
non-empty, and its `fingerprint`, the pressed one and `shown` all agree (`changed`); marks it `sending`; calls
`connect.perform` once, with the proposal's id for that try (`proposals.perform_id`); marks it `sent` with the receipt, `unknown` when the service says
`unknown_outcome`, `already` or `internal` or goes silent once it was asked, or back to `open` with the service's own
sentence for a refusal or a service that was never reached; and says the receipt as a notice. The performer answers a
proposal that was sent already with its old receipt and asks the service nothing, and one that is `sending` with
`busy`. `again` works as for mail: only after the person's choice. Each press that goes ahead is a try of its own: the
service is given `p3` the first time and `p3-2`, then `p3-3` for the next presses of the same proposal, so no press is
repeated under the same id: after one that the service refused, that did not reach it or that ended `unknown`, the
person's next press sends the next id. When a press went, the next turn that takes up the conversation is told in fixed
words (`the person pressed Send on your reply`, `... Create on your new task`, `... Comment on your comment`) and
never the receipt, which names a person or a place. A proposal that was `sending` when agentd stopped
comes back `unknown`: agentd says "I can't tell whether your reply in #launch went when I restarted. Look there
before you press again." as a notice (tone `ask`), and tells every bar that connects the proposal as it stands.

What agentd refuses. A press, every `proposal` message, a `card_action` and a `notification` are the person's: from a
process inside an agent's scope, or one agentd cannot name, a press is refused (`agent`, "That
press came from inside an agent's turn, and sending is yours..."; `no_peer` when the sender cannot be told) and the
others are ignored. A `card` that a client
writes to agentd's socket is taken as a picture only (`cards.accept(..., diagrams_only=True)`): a message, task or
list card is made by agentd's own connection code, never by `show_card`, since a message card in the agent's hands would
be words dressed as somebody else's. A `connect-tool` for a turn that is not running is answered "That turn is
over, so connections stay as they are."

**The agent's tools** (os-mcp, `connect/tools.py`; each one line to agentd as `{"type": "connect-tool", ...}`, answered
with `connect-result`; there is no tool that sends):

| tool | does |
|---|---|
| `messages_unread(limit?)` | the unread messages to the person (20 when `limit` is not given, at most 50), as text inside the other-people's-words mark, and shows the list card |
| `message_thread(ref)` | one thread's messages, same mark; opens its message card |
| `tasks_waiting(service?)` | the items that wait on the person, same mark |
| `calendar(from?, to?, ref?)` | the events of one day (today when no date is given) or of a span of at most 45 days, or one event with its notes, same mark; a single day also shows its card ([CALENDAR.md](CALENDAR.md#the-agents-tool)) |
| `connections()` | what is connected and in what state (the service's own words, no tokens), and the boxes a new task or a comment takes in each service (use those keys with `propose`). It names no workspace and says nothing of what a connection reads (a workspace's name is its administrator's words), is not inside the other-people's-words mark and does not taint the turn |
| `propose(kind, target, content)` | a proposal made `created_by: "agent"`, its card shown, the line "Reply to Priya is ready. Sending is yours." (the first time one is put on a card, `I never press Send for you. Change anything in it first if you like.` follows it, once). `content` is a string (a reply) or an object of the task's boxes. The place and the name in the line come from the service, never from the model, so there is no `where` argument |
| `connect_start(service)` | sets a service up: `slack`, `linear`, `notion`, `jira`, `todoist`, `clickup`, `google-calendar` or `outlook-calendar`. Opens its page in the panel, lets the hands press what `[[setup]]` of `leaving.toml` names for it until the turn ends, and answers with the steps and the page. Refused for a service the person did not name in the conversation ([setting up](#setting-up-by-the-agent)) |
| `connect_key(name)` | takes a key off the page the hands are on into the connection: `app_token` or `user_token` (Slack), `link` (a calendar's private link). Only after `connect_start` in the same turn; the key never reaches the model |

A turn that has called `messages_unread`, `message_thread`, `tasks_waiting`, `calendar` or a mail read tool is tainted until
it ends (the mark stays with the conversation it resumes into, as for mail); a call that finds nothing put no other
people's words in front of the model and taints nothing. `typed` is the person's own words for
the turn, as for mail drafts. A `propose` with `target` not a ref the service knows is refused, and so is one with a box the tool does not have or a
required box left empty; characters the card would refuse are stripped. When the turn read something else that is not the person's (a page, the screen, a
request from a session), what it proposes is counted as tainted too: the card warns unless every word is the person's
own typed words. What the four read tools (`TEXT_TOOLS`) return is replaced in the turn log by
`[messages, tasks and meetings not kept]`, as mail's is, and what `connect_start` returns, which quotes a page, is kept
out as a browser tool's is.

#### Setting up by the agent

With the AI there, a setup is a turn's work and signing in is the person's ([the brief](design/setting-up.md)). The word
`connect <service>` is then an ordinary turn, and the card's Connect button and the calendar question's buttons queue one
in the same words (`Says.by_agent`, origin `offer`, so the words count as a press and not as typing). `connect_start`
takes over a walk that was pointing the person through that service (`Says.hand_over`: it stops without a word and its
connection is picked up), opens the service's page with the hands (`setting_up.Setups`), and grants the `[[setup]]`
presses for that service for the rest of the turn. At a sign-in the agent hands the browser over and calls
`browser_wait`, which gives it back when the page stops asking. Slack's two tokens and a calendar's private link are
taken with `connect_key`, from pages of the app's own settings only, and of one app for both tokens. A screenshot is
refused while a page on the screen shows a key or is one where keys are made. Without the AI (signed out, resting or
offline) the same words run the walk below, which points and leaves every press to the person.

**Notices and cards from pushes** (`connect/watch.py`): a `message` push the person should see becomes a notice
(source `connect`, tone `step`, at most one line "Priya Shah in #launch: Legal just signed off. Can we lock the 14th…"
with the text cut at 100 characters, chips `Reply` and `Open`, ttl 60 s). A message that is not unread, one dated more than
two minutes away from the time it is pushed (older: a backfill after a reconnect) and one whose ref was said already are left to the unread
list. Reply opens a proposal and its message card; Open opens the message on the service's own page, or, when the
message has none, its message card. New messages from the same conversation replace the previous notice instead of
stacking. A `task` push is one notice ("Linear, assigned to you: ..."), chips `Open` and `Comment`, ttl 120 s. A
`connection` push to `error` or `blocked` is one warning notice (tone `error`, chip `Show`, ttl 600 s), once for each state. A calendar that is `blocked` hides its link, which is no trouble and gets none, and neither does a calendar that is being connected just then, because its setup says it itself (`Says.quiet`). A warning goes when another line comes to say the same (`Says.hush`). Receipts are one notice ("Posted in #launch · 11:04", tone `done`, ttl 120 s, chip `Open in Slack` (or in the tool's name) when the
receipt has a page); a press whose outcome is unknown is one error notice ("I can't tell whether that went. Look in
Slack before you press Send again."). `agenda.py` hears a `calendar` push, and is told each time the service answers (at the
start, and when it was away: `Watch(joined=...)`), and when the clock was set or the machine woke: it draws the open day
again and works out when the next lines before a meeting are due ([CALENDAR.md](CALENDAR.md#the-line-before-a-meeting)). A `connection` push about a calendar goes there too, and draws the
day again.

**Launcher words** (exact, no model; the first two groups also after an opening verb such as `show` or `open`): `slack`, `messages`, `unread`, `what did i miss`, `what did i miss on slack` open the
list card of unread messages; `connections`, `connected`, `whats connected`, `what is connected` open "Connected
here"; `connect slack`, `connect linear`, `connect notion`, `connect jira`, `connect todoist`, `connect clickup`
start the setup (a turn that does it, or the walk when the AI is not there); `today` and `connect calendar` are the calendar's
([CALENDAR.md](CALENDAR.md#the-word)). These words win over an app of the person's with the same name (as mail's do;
`calendar`, `my day` and `my calendar` alone give way to such an app), a project folder called `slack`, `messages`
or `calendar` does not take its word (`launcher._fixed_word`), and `apps.create` refuses an app named `slack`, `messages`,
`unread`, `connections`, `connected` or `today` (`apps.CLAIMED`, with `autopilot`), since it could never be opened from
the pill; of all these words Tab offers `messages`, `connections` and `today` only.
The `connect <service>` words are the person's own: a word written to agentd's socket from a process inside an agent's
turn is answered "Connecting a service is yours to do. It cannot be done from an agent's turn." and does nothing.
Typing `send it` (and the other words mail's use) while a reply or a ticket waits on a card is answered "Sending is
yours. It's under the pointer." without a model and without a send, as it is for a mail draft.

## Cards

`cards.accept` takes three more kinds beside the diagram. Each of the three has `id` (letters, digits and `_ . : @ / + = -`,
at most 200), `title` (at most 80 characters), `source` (`"connect"`, `"notification"`, `"mail"`, `"calendar"`, `"autopilot"`, `"updates"`, `"holding"`, `"running"` or `"commands"`; no code makes a card with source `mail`, but the check accepts
it and its `via` is "Mail"), `say` (one sentence, at most 160) and is checked again by agentd, so nothing malformed
reaches the bar. Text is plain. The check adds `via` (the source word on the card's head:
"Slack", a tool's name, the app a notification came from, "Mail", "Calendar", "This computer" on a list the computer makes itself (Autopilot's, updates, holding, running and commands), or "Connections"), `text` (the card in words, for
copying and screen readers), `when` on each thread row and `button` on each reply or proposal. Limits: a message's text
4000 characters (the cards agentd makes cut a thread row at 1200), the last six of a thread, at most 4 warnings, and for a list at most 12 rows (40 on Autopilot's, holding and running, 250 on [the card of what can be typed](architecture/commands.md)) with at most 2 buttons
each. The content of a reply (20 000 characters) and each box of a task (5000, at most 12 boxes) is what would be sent,
so it is refused, never cut or cleaned, when it is over the limit or holds control, invisible or direction-changing
characters.

**message** (`{"type": "message", ...}`):

```
{"type": "message", "id", "title": "Priya Shah in #launch", "source": "connect",
 "thread": [{"ref", "from", "text", "ts", "mine": bool, "unread": bool}],          # the last six, oldest first
 "reply": {"proposal": "p3", "kind": "slack_reply", "target", "where": "#launch", "content", "warnings": [...],
           "fingerprint", "ready": false, "state": "open", "by": "person", "receipt": null, "note": ""},
 "open": {"kind": "url", "value": "https://..."} | null, "say": "Reply in #launch. Sending is yours."}
```

A card whose source is `notification` has `"reply": {"proposal": null, "kind": "copy", "where": "Teams", "content": ""}`:
its button says "Copy and open", copies the words and opens the page, and is not a send (no ring, no "Yours"). The
button is live only when there is text. The shell sends `card_action` `copy_open` with `text`; agentd copies it (the first 4000 characters)
with `wl-copy` (nothing else does) and then invokes the notification, so the page that sent it comes forward. If the copy
fails, the notification is not invoked and Bombadil says "I could not copy that. Your words are still in the box."; if
the bar no longer holds the notification, it says "The app that sent that is not holding it any more."

**task** (`{"type": "task", ...}`): `title`, `service`, `status` (at most 60 characters), `why` (at most 240), `fields: [{"key", "label", "value", "edit": "line"|"text"|"date"|
null}]`, `proposal` as above with `kind` `task_create` or `task_comment` and `content` the fields as an object, `open`,
`say`. The one button is "Create" or "Comment". A press carries one value per box (`""` for an untouched box).

A message and a task card also carry `lines`, the two sentences (`sending`, `unknown`) the card shows while a press is
in flight and after an unknown outcome, so the bar never writes them itself. After an unknown outcome the button returns only once
the person ticks "I looked in Slack" (the card's `via`); the press then carries `again: true`.

**list** (`{"type": "list", ...}`): `rows: [{"id", "title", "sub", "when", "state": "ok"|"warn"|"bad"|"new"|"gone"|"active",
"actions": [{"id", "label", "style": "primary"|"quiet"}], "opens": {"kind": "card", "value"} | {"kind": "url"|..., "value"} | null}]`,
at most 12 rows (40 for `source` `autopilot`, `holding` or `running`, 250 for `commands`). A row may also have `section`, the heading of its group, which the list
draws above the first row of each. An action's `id` is one of the `card_action` words below; `opens` of kind `card` names a card or row id,
and any other kind is one a diagram box opens (`path`, `unit`, `package`, `url`, `turn`). A list may also have `layout`, of
which there are two, `"day"` (the time leads each row, and `text` has it first) and `"words"` (a word, and beside it what it
does, with no mark), and `foot`, one line under the rows (at most
160 characters). Unread messages, "Connected here", the day ([CALENDAR.md](CALENDAR.md#the-day)) and
[Autopilot](architecture/autopilot.md) (the one whose rows have a `section`) are lists.

The shell tells agentd about a card with `{"type": "card_action", "card", "row"?, "action"}` (`open`, `disconnect`,
`connect`, `copy_open`, `dismiss`, `join` on the day's card, `pause`, `resume` and `stop` on a row of Autopilot, and `update` on the updates card), the
proposal messages above and `press`. None of them reaches the model. The
send button has the orange ring and "Yours: Send" ("Yours: Create" or "Yours: Comment" on a task) while the proposal is `ready` (open, and `shown` equals its
fingerprint) and the box still holds exactly the proposal's `content`; it waits (as Mail's does) until the box has
drawn exactly what would be sent. A press carries the `fingerprint` the shell was last told for the content it
draws. After an `edit` the shell keeps what the person is typing and takes from agentd's update the proposal's state,
`ready`, fingerprint, warnings, note and receipt (its content goes into a box only when nobody has typed in it), with
one exception: agentd takes characters that draw as nothing out of what a
box holds (words pasted from a page often have some), and says what the box held in `cleaned_from` on its update.
While the box still holds exactly that (nothing was typed after the edit it was about), the shell writes the cleaned
words into it, so that what is read is all of what goes and the button is not left dark for a reason no one can see. The ring waits 300 ms after the button becomes ready, so a click already on its
way to something else does not press. A box is read-only unless the proposal is `open`. A card takes the keyboard only
after the person's Reply or a click in its box, and a list only when Tab is pressed in an empty pill (Shift+Tab leads back); a card with a box is drawn on the one screen the person was on when
it arrived, and a newer card replaces one being typed in (the typed words are flushed to agentd first and kept there
as a draft); a picture waits until nobody writes, unless a word asked for it, the keyboard is not on the card and the words in it are a draft agentd has, and so does a list that a turn shows in the middle of a sentence. A card with a box is at most 560 wide, and so is the day; any other list at most 480. agentd keeps the one message, task or list card that
is open and sends it, with its proposal as it stands then, to a bar that connects later. A list that agentd draws again
by itself, or after a press on it (the day, Connected here), is sent as `{"type": "card", "card", "refresh": true}`: a
bar that still has the card draws it anew, and one that has put it away leaves it away. agentd drops it when another
card was opened meanwhile. The same list drawn again keeps the keyboard. When a card that has the keyboard goes, or
gives way to a card of another kind or to another list, the keyboard goes back to the windows, so that what is typed
next is not lost and presses nothing in the new one.

**Connected here** is the list card "Connected here": each mail account (from the mail service), the Slack app, each
calendar ("Calendar: Work") and each tool, one row each with what it reads (`reads`), its state, and "Disconnect" (mail's
`remove_account` or `remove_connection`); a service not yet connected is a quiet row with "Connect". What is connected
comes first. A calendar that works and has something to say (how old its copy is) shows that in place of what it reads.
The quiet row of the calendar ("Calendar", "Your meetings and what is due.") is there while no calendar is connected, and
also while one is in `error`, even when another works; else another is connected by typing `connect calendar`. The list opens by its words
(`connections`, `connected`, ...), or by Show on the warning notice of a connection in trouble, as a list card. The [holding card](architecture/memory.md) does not list it yet.

## Notifications (replacing mako)

`shell/Notifications.qml` is Quickshell's `NotificationServer` (the `org.freedesktop.Notifications` name). It says it
can carry actions and a body and nothing else (no markup, links, images, inline reply or keeping a notification across
a restart of the bar); Chromium sends clicks and actions only to a server that advertises actions. Each
notification is sent to agentd as `{"type": "notification", "id", "app", "summary", "body", "urgency":
"low"|"normal"|"critical", "icon", "actions": [{"id", "label"}]}`, and the bar keeps the notification tracked until
agentd says `{"type": "notification_invoke", "id", "action"?}` (the shell invokes the notification's action, which for
a browser tab focuses it) or `{"type": "notification_close", "id"}`. agentd's `notifications.py` decides what
the person sees: a notice with the sender and preview ("Priya Shah: Legal just signed off", source `notify`, ttl 10 s,
30 s for critical) with Reply (a message card built from the notification, source `notification`) and Open
(`notification_invoke` with the notification's `default` action, so the page that sent it comes forward; no other action of the app's is ever invoked from here); at most one notice per app per two seconds (a
burst becomes "+N" on the last); no notice at all for a notification whose summary and body are empty (it is closed in the bar). The
notification text is other people's words; text that is not a string counts as empty, and a notification with the
same shell id as one still held updates that notice while it is up instead of making a new one. The bar holds at most 64 notifications (the oldest is dismissed when a
65th arrives), cuts text at 2000 characters and actions at 8; one that arrives while agentd is away waits and is
sent once. An invoke with no matching or default action dismisses it, so Open on a notification that has no `default` action puts it away. A notice that ends (its time ran out, or the person put it away) without a Reply closes its notification in the bar; one with its card open stays until the card is put away. agentd holds at most 64 itself and closes the oldest to make room. `mako` is not in `iso/packages.x86_64`, Bombadil's Hyprland config (`share/hypr/bombadil.lua`) does not start it, and the image carries no `mako.service.d/restart.conf` drop-in.

## The image

`python-mcp` (2.3.0 in Arch's `extra` on 2026-11-09) and `python-httpx` are in `iso/packages.x86_64` (and in the `depends` of the `bombadil` package, which a test holds to that list). `python-mcp` pulls
`python-mcp-types` and `python-httpx2` as well as the SDK's other dependencies, from `extra` too;
`python-httpx` is listed because `slack.py` imports it. `wl-clipboard` (for `wl-copy`) and `libnotify` (for
`notify-send`) are in the list too, and `mako` is not. The VM smoke imports `httpx`, `httpx2` and `MCPError` (which
exists only in 2.x, so it is also a version guard).
A snapshot rollback of the whole root also rolls back `/var/lib/bombadil-connect`: the tokens return to what they
were then (one the person has since replaced or had revoked comes back, and the connection says so when the service
refuses it), and the ids of the presses performed since are forgotten. A rollback cannot take back what went out: a
post stays posted, and a proposal that was sent stays sent in the person's own state, which is in the home directory
that a rollback does not touch, so it answers with its old receipt and asks the service nothing. `bombadil-connect.service`
is a system unit (`User=bombadil-connect`, `StateDirectory=bombadil-connect` mode 0700, `RuntimeDirectory=bombadil-connect`,
`NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome=yes`, `PrivateTmp`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`,
`MemoryMax=300M`, `OOMPolicy=continue`, `Restart=on-failure`, and the kernel-facing keys systemd offers that the service does not need:
`PrivateDevices`, `ProtectKernelTunables`, `ProtectKernelModules`, `ProtectControlGroups`, an empty
`CapabilityBoundingSet`, `RestrictNamespaces`, `RestrictRealtime`, `RestrictSUIDSGID`, `LockPersonality`; not
`ProtectProc` or `PrivateUsers`, because the press check reads `/proc/<pid>` of the caller), turned on once by the `bombadil` package's scriptlet (its name is in `usr/share/bombadil/enable.system`, so a person who turns it off keeps it off through updates); the unit file is `packaging/bombadil/root/usr/lib/systemd/system/bombadil-connect.service` and the user comes from
`/usr/lib/sysusers.d/bombadil-connect.conf` (`packaging/bombadil/root/usr/lib/sysusers.d`). `OOMPolicy=continue` is there for the
child that reads a calendar file: it offers itself as the first process to go when memory runs out, and without the key systemd
would stop the service with it. The package links `bombadil-connect` and `bombadil-browserd` into `/usr/bin`, where both units start them. `bombadil-browserd.service` is a user unit like mail's: it starts at login, before the session has a screen, so the session's `hyprland.start` hook hands it the display and the compositor's instance and starts it again, as it does for mail (opening a page starts Chromium on that display and slides the panel in), and `KillMode=process` lets a browser it started outlive a restart of the service. `share/skills/bombadil-connect/SKILL.md`
tells the agent what it may and may not do, and is linked into `/etc/skel/.claude/skills` and `.agents/skills` (`packaging/bombadil/root/etc/skel`; a home that lacks the link gets it from homefix at the next agentd start).

`bombadil-smoke` (`packaging/bombadil/root/usr/bin/bombadil-smoke`) checks the image for all of this: the commands and the
skill are installed, `mako` is neither installed nor running, `bombadil-connect` exists as a user with the shell
`nologin`, the unit is enabled, active and hardened as systemd loaded it (`User`, `NoNewPrivileges`, `ProtectSystem`,
`ProtectHome`, `PrivateTmp`, `RuntimeDirectoryMode`, `MemoryMax`), `/var/lib/bombadil-connect` is 0700, owned by it and cannot be
listed by the person's own process, and `status` is answered to that process; the browser service is enabled, active and answers `status`; the
shell owns `org.freedesktop.Notifications` and a `notify-send` notification becomes a notice with chips, which the bar shows on its line. With the unit run
for a moment on the fake engine in a scratch database (and put back after), `status`, `connections` and `messages`
answer. In the `undo` mode of the smoke test, the checks that `mako` is not running, of the notification and of the
fake engine are left out.

## Modules

| Module | Owner of |
|---|---|
| `ws.py` | the WebSocket client and the framing a fake server needs |
| `connect/driver.py` | the driver interface, shapes, `fingerprint` |
| `connect/protocol.py` | codes, `clean_message`, `clean_task`, `clean_event`, ids and refs, framing |
| `connect/store.py` | `Store(path)`: connections, secrets, seen times, performed ids; a `Secrets` per connection |
| `connect/service.py` | `Service`, the ring, the ops, the `perform` checks, `main()` |
| `connect/client.py` | the blocking client (`Connection`, `request`, `notify`, `ConnectUnavailable`, `ConnectError`) |
| `connect/manifest.py` | the Slack app's manifest and the address that makes Slack show it ready to create |
| `connect/slack.py`, `slack_setup.py` | the Slack driver and its setup recipe |
| `connect/mcpconn.py`, `recipes.py` | the MCP driver and the recipe loader |
| `connect/caldriver.py`, `ics.py`, `calstore.py`, `calendar_setup.py`; `agenda.py`, `today.py`, `calls.py` | a calendar's driver, the reader of its file, the copy and the setup recipe; the day, its card, Join and the line before a meeting at agentd ([CALENDAR.md](CALENDAR.md#parts)) |
| `browserd/` | the service, the CDP session, the overlay script, the client; and the hands: `hands.py`, `handtab.py`, `handpage.py`, `look.py`, the guard `leaving.py` with `share/bombadil/leaving.toml`, and `tools.py` with the agent's browser tools and agentd's broker |
| `proposals.py`, `outbox.py` | proposals and the press path |
| `connect/tools.py`, `connect/watch.py`, `notifications.py` | the agent's tools, pushes to notices and cards, notifications to notices |
| `connect/cardmake.py` | the message, task and list cards as plain dicts, from what the service, the mail service or a proposal said |
| `agentd.py` | the wiring: `_press`, `_connect_tool`, `_proposal_op`, `_card_action`, `_notification`, and `_persons`, which says whether a client is the person's |
| `procs.py` | `in_turn_scope` and `cgroup_of`: whether a process is inside an agent's scope (`AGENT_SCOPES` has the names) |
| `mcp_server.py`, `cardtools.py` | `mcp_server.py` registers the eight tools (`connect.tools.register`); `show_card` in `cardtools.py` draws diagrams only |
| `paths.py` | `connect_socket`, `connect_state`, `browserd_socket`, `leaving_table`, `proposals_file` |
| `cards.py`, `shell/MessageFace.qml`, `TaskFace.qml`, `ListFace.qml` | the card kinds, their checks and the faces that draw them |
| `shell/CardHost.qml` | the card's frame and its face, by the card's type |
| `shell/Draft.qml`, `DraftBar.qml` | the rules that make the press the person's, and the warnings, the receipt and the button under the box |
| `shell/CardBox.qml`, `CardButton.qml` | the box the person writes in, and the button in three tones |
| `shell/CardScroll.qml`, `ScrollThumb.qml` | a face's own scroll and its mark |
| `shell/PillState.qml` | the card the bar shows, and what it tells agentd about a draft, a press and a card button |
| `shell/Notifications.qml` | Quickshell's `NotificationServer` |
| `shell/shell.qml` | loads `Notifications.qml` and writes what it sends to agentd; keeps a card with a box on the one screen the person was on |
| `plaintext.py` | the one list of characters that draw as nothing (`strip`, `has_hidden`) |
| `launcher.py`, `apps.py` | the words the pill answers itself (`CONNECT_VIEWS`, `CALENDAR_WORDS`, `connect <service>`, `apps.CLAIMED`) |
| `narrate.py` | the line of each of the eight tools and what counts as read (`CONNECT_READS`) |
| `notices.py` | the lines above the pill; `one_line` takes characters that draw as nothing out of a notice's words |
| `connect/fake.py` | `FakeDriver`, the sample workspace and task list; `FakeCalendar`, a calendar with a sample day |

`BOMBADIL_CONNECT_ENGINE=fake` runs the service on a `FakeDriver` with sample messages and tasks, as mail's fake
engine does: `scripts/dev-session.sh` (by default), the desktop test and the VM smoke use it, and so can anyone without an
account. With `BOMBADIL_CONNECT_FAKE_CALENDAR=1` beside it the store also starts with one calendar, "Work", whose day is made
up around the present time; a calendar that is added on the fake waits for a link and then has the same day.
