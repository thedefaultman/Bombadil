"""Every word the pill answers itself, with one plain line on each: the card "What you can type" and
`bombadil commands` (docs/architecture/commands.md).

The words live in launcher.py's tables. This file only says which of them to show, in which group, and what each one
does. tests/test_commands.py walks launcher.py's tables of words, its verbs for Autopilot and the forms of a coding
session, so a new word with no line here fails the tests. The person's own apps, projects and made words come after.

A line is checked against this computer before it is shown (`groups`): a folder or an app of the person's can take a
word, and the card must say what Enter would really do.
"""

from dataclasses import dataclass

from . import dev, launcher
from .loop import words as wordbook

CARD_ID = "commands"
SOURCE = "commands"
TITLE = "What you can type"
SAID = "Here is what you can type."              # the line above the pill, when the card was asked for in words
FOOT = "Press a line, then Enter. Or hold Super+Space and say it. Scroll for more."
MAX_YOURS = 30                                  # apps, projects or made words listed by name before "and more"
SAY_WIDTH = 30                                  # the words' column in a terminal, at its widest
TAKEN = "A folder or an app of yours has this word."        # a word of Bombadil's that something of theirs took
TAKEN_YOURS = "Typing this name does something else here."  # a name of theirs that something else answers to


@dataclass(frozen=True)
class Line:
    say: str                                    # what the row shows, and what a press puts in the pill
    does: str                                   # one plain sentence, short enough for one line of the card
    covers: tuple[tuple[str, str], ...]         # the launcher actions it stands for (see `key`)
    fill: str = ""                              # what goes in the pill when it is not `say`: "connect "
    probe: str = ""                             # a whole sentence to check, when `say` still needs a word
    alts: tuple[str, ...] = ()                  # other spellings, for when `say` is taken on this computer
    live: bool = False                          # only on the USB stick
    installed: bool = False                     # only on an installed computer: the stick cannot do it
    turn: bool = False                          # only while a task runs: dim otherwise, or it would go to the AI


def _of(kind: str, *targets: str) -> tuple[tuple[str, str], ...]:
    return tuple((kind, t) for t in (targets or ("",)))


def key(action: launcher.Action) -> tuple[str, str]:
    """What an action does, in the two words `Line.covers` uses."""
    kind = action.kind
    if kind in ("hold", "rest", "widget", "kept"):
        return kind, action.verb        # (which widget, or which thing in Autopilot, is the person's to say)
    if kind == "session":
        return kind, action.tool if action.verb == "start" else ""     # a tool starts one; a name opens one
    if kind == "note":
        return kind, "add" if action.verb == "add" else "open"
    if kind == "picture":
        return kind, action.target.split(":")[0]
    if kind in ("project", "end", "sessions", "choose", "terminals"):
        return kind, ""                 # (which session or which terminal is the person's to say)
    if kind == "noticed":
        return kind, "open"
    return kind, action.target


GROUPS: tuple[tuple[str, tuple[Line, ...]], ...] = (
    ("See what is going on", (
        Line("running", "Windows and programs, with Close and Stop", _of("running")),
        Line("what are you holding", "What waits, and what is stuck", _of("holding")),
        Line("autopilot", "Routines, reminders, watchers", _of("autopilot"), alts=("what runs on its own",)),
        Line("pause …", "One by name. Also resume, stop, run",
             _of("kept", "pause", "resume", "stop", "run"), fill="pause "),
        Line("history", "Recent tasks", _of("history")),
        Line("chat", "Past questions and full answers", _of("chat"), alts=("open chat",)),
    )),
    ("Stop and undo", (
        Line("stop", "Stops the AI", _of("stop")),
        Line("undo", "Takes back the last task", _of("undo"), installed=True),
        Line("redo", "Puts it back", _of("redo"), installed=True),
        Line("why", "Why this step, while a task runs", _of("why"), turn=True),
    )),
    ("From your phone", (
        Line("remote", "Turns remote control on", _of("remote"), alts=("remote control",)),
        Line("remote status", "Is remote control on?", _of("remotestatus")),
        Line("remote stop", "Turns remote control off", _of("remotestop"), alts=("stop remote control",)),
    )),
    ("Open and close", (
        Line("browser", "The browser panel", _of("panel", "browser"), alts=("web browser",)),
        Line("terminal", "The terminal panel", _of("panel", "terminal"), alts=("console",)),
        Line("files", "The file manager", _of("panel", "files"), alts=("file manager",)),
        Line("hide", "Puts every panel away", _of("hide"), alts=("hide everything",)),
        Line("close window", "The front window, if nothing is lost", _of("window", "front")),
        Line("close terminals", "Idle ones. Also close terminal 2", _of("terminals")),
        Line("close chat", "Closes the chat panel", _of("closechat")),
        Line("brain", "All about what is in front of you", _of("brain"), alts=("open the brain",)),
        Line("why is this here", "Who made it, and when", _of("whyhere")),
    )),
    ("Desk cards", (
        Line("desk", "Folds or unfolds the cards", _of("desk")),
        Line("widgets", "Choose which cards stay", _of("widgets")),
        Line("show machine", "Puts a card up (also now, away…)", _of("widget", "open")),
        Line("hide machine", "Puts a card away", _of("widget", "hide", "close")),
        Line("keep machine", "Keeps its card on the desk", _of("widget", "keep")),
        Line("how’s the machine", "Its health card", _of("widget", "open")),
    )),
    ("Your day and messages", (
        Line("today", "Meetings and what is due", _of("messages", "today"), alts=("my day",)),
        Line("mail", "The Mail window", _of("mail", "mail")),
        Line("messages", "Unread messages", _of("messages", "unread"), alts=("unread",)),
        Line("connections", "What is connected", _of("messages", "connected")),
        Line("connect …", "slack, linear, notion, jira, todoist, clickup",
             _of("connect", "slack", "linear", "notion", "jira", "todoist", "clickup"),
             fill="connect ", probe="connect linear"),
        Line("connect calendar", "Google or Outlook", _of("connect", "calendar")),
        Line("note: …", "Saves a line to your notes", _of("note", "add"), fill="note: ", probe="note: milk"),
        Line("note", "Opens the notes", _of("note", "open")),
    )),
    ("The AI", (
        Line("what do you know about me", "What it remembers, with Forget", _of("memory")),
        Line("noticed", "Things you keep asking for", _of("noticed", "open")),
        Line("sign in", "Signs in to the AI", _of("signin")),
        Line("use claude", "Claude runs this computer", _of("provider", "claude")),
        Line("use codex", "Codex runs this computer", _of("provider", "codex")),
        Line("pause ai", "Rests the AI until you resume it", _of("rest", "pause")),
        Line("resume ai", "Wakes it again", _of("rest", "resume")),
        Line("model", "Choose the model and effort", _of("modelcard")),
        Line("use opus", "Also fable, sonnet, haiku", _of("model", "fable", "opus", "sonnet", "haiku")),
        Line("effort high", "Also default, low, medium, xhigh, max",
             _of("effort", "default", "low", "medium", "high", "xhigh", "max")),
    )),
    ("This computer", (
        Line("this computer", "Its hardware, and what works", _of("picture", "computer")),
        Line("will my wifi work", "Also camera, sound, touchpad…", _of("picture", "computer")),
        Line("how am i connected", "Your network, drawn", _of("picture", "network")),
        Line("where did my disk go", "Your disks, and how full each is", _of("picture", "disks")),
        Line("what starts when i boot", "What starts at boot, drawn", _of("picture", "boot")),
        Line("what’s playing where", "Which sound goes where", _of("picture", "sound")),
        Line("my screens", "Your screens, drawn", _of("picture", "screens")),
        Line("what does … need", "What a service depends on", _of("picture", "service"), fill="what does "),
        Line("battery", "Charge and time left", _of("battery")),
    )),
    ("Settings", (
        Line("settings", "Sound, Wi-Fi, screen and power", _of("settings"), alts=("quick settings",)),
        Line("wifi", "Pick a network", _of("wifi")),
        Line("bluetooth", "Pair a device", _of("bluetooth")),
        Line("turn wifi on", "Turns the radio on", _of("wifi_on")),
        Line("turn bluetooth on", "Turns the radio on", _of("bluetooth_on")),
        Line("sound", "Volume, output and microphone", _of("sound")),
        Line("volume up", "Louder", _of("volume_up")),
        Line("volume down", "Quieter", _of("volume_down")),
        Line("mute", "Sound off", _of("mute")),
        Line("unmute", "Sound back on", _of("unmute")),
        Line("brightness", "Says it, and opens Display", _of("brightness")),
        Line("brighter", "Brighter screen", _of("brightness_up")),
        Line("dimmer", "Dimmer screen", _of("brightness_down")),
        Line("display", "Screen size and brightness", _of("display"), alts=("display settings",)),
        Line("power", "Battery, the lid and sleep", _of("power_settings"), alts=("power settings",)),
        Line("power saver", "Saves battery", _of("power_saver")),
        Line("balanced", "The usual power mode", _of("power_balanced")),
        Line("full power", "Fastest, uses more battery", _of("power_full")),
        Line("set a password", "Changes your password", _of("password")),
        Line("version", "Which Bombadil this is", _of("version"), alts=("what version",)),
        Line("voice", "Your name, and how it talks", _of("voice")),
    )),
    ("Power and upkeep", (
        Line("lock", "Locks the screen", _of("lock")),
        Line("sleep", "Suspends the computer", _of("sleep")),
        Line("restart", "Restarts it at once", _of("restart")),
        Line("shut down", "Powers it off", _of("shutdown")),
        Line("update", "Installs all updates", _of("update"), installed=True),
        Line("updates", "Only shows what waits", _of("updates"), installed=True),
        Line("install", "Puts Bombadil on this computer", _of("install"), live=True),
        Line("recovery key", "Shows it, until you have saved it", _of("showkey"), installed=True),
        Line("new recovery key", "Replaces the disk’s key at once", _of("newkey"), installed=True),
        Line("hold everything", "Routines and upkeep wait", _of("hold", "hold")),
        Line("resume everything", "Lets them start again", _of("hold", "release")),
    )),
    ("Coding", (
        Line("sessions", "Your coding sessions", _of("sessions")),
        Line("claude …", "A session in ~/Projects. Also codex, shell",
             _of("session", "claude", "codex", "shell", "") + _of("project"), fill="claude ", probe="claude acme"),
        Line("end …", "Ends a coding session", _of("end"), fill="end ", probe="end claude acme"),
    )),
    ("Help", (
        Line("commands", "This list", _of("commands"), alts=("what can i type",)),
        Line("tips", "Example things to ask", _of("tips"), alts=("show tips",)),
    )),
)

# What only a terminal does: shown so it can be found, and never pressed, because the pill would hand it to the AI.
TERMINAL: tuple[tuple[str, str], ...] = (
    ("bombadil", "Every terminal command, in full"),
    ("bombadil commands", "This list, in a terminal"),
    ("bombadil ask \"…\"", "Ask the AI from a terminal"),
    ("bombadil watch", "Every step of the last task"),
    ("bombadil status", "Is the agent busy?"),
    ("bombadil remote url", "The link to open on your phone"),
    ("bombadil remote show", "Look inside the remote session"),
    ("bombadil brain find …", "Search the history of your files"),
    ("bombadil mail add …", "Add a mail account"),
    ("bombadil doctor", "The last health check"),
    ("bombadil snapshot", "A restore point now"),
    ("bombadil terminal", "A new terminal window"),
    ("bombadil open …", "A link, in the browser panel"),
)
TERMINAL_GROUP = "In a terminal only"


class _Projects:
    """Stands in for agentd's coding sessions when a line about them is checked: one folder, acme, and one session."""

    def __init__(self):
        self.sessions: dict = {}

    def project(self, word):
        return type("Folder", (), {"name": "acme"})() if word == "acme" else None

    def named(self, _word):
        return []

    def on_project(self, _folder):
        return []

    def names(self):
        return []


def _does(line: Line, say: str, app_list: list, dev_names) -> bool:
    """Does typing `say` still do what the line says, here?"""
    probe = line.probe or say
    if "…" in probe:
        return True                  # (a stem with nothing to check: "what does … need")
    coding = {("session", ""), ("project", ""), ("end", "")} & set(line.covers)
    found = launcher.match(probe, app_list, _Projects() if coding else dev_names, busy=True, use_words=False)
    return found is not None and key(found) in line.covers


def _spelling(line: Line, app_list: list, dev_names) -> str:
    """The spelling that does what the line says on this computer, or "" when none does."""
    return next((say for say in (line.say, *line.alts) if _does(line, say, app_list, dev_names)), "")


def _opens(found: launcher.Action | None, entry: dict) -> bool:
    """Is that action this entry, being opened? Not another app, a project of the same name, or a close."""
    if found is None or found.kind != entry["kind"] or found.verb != "open":
        return False
    return found.target == entry["name"] or found.kind == "project" and dev.key(found.target) == entry["name"]


def _row(say: str, does: str, fill: str, terminal: bool = False) -> dict:
    return {"say": say, "does": does, "fill": fill, "terminal": terminal}


def _cut(found: list, row) -> list[dict]:
    """A row for each of the first MAX_YOURS, and one that counts the rest."""
    rows = [row(item) for item in found[:MAX_YOURS]]
    if len(found) > MAX_YOURS:
        rows.append(_row("…", f"And {len(found) - MAX_YOURS} more: type a name.", ""))
    return rows


def _own(entry: dict, does: str, app_list: list, dev_names) -> dict:
    """The row for an app, a project or a named session: the first way of typing it that opens that very thing."""
    words = entry["words"]
    if entry["kind"] == "session":      # two projects can each have a "reviewer": then the project is said too
        more = [f"{word} on {entry['name'].split('/')[0]}" for word in words]
    else:
        more = [f"open {word}" for word in words]
    say = next((w for w in (*words, *more)
                if _opens(launcher.match(w, app_list, dev_names, use_words=False), entry)), "")
    return _row(say, does, say) if say else _row(words[0], TAKEN_YOURS, "")


def _made(app_list: list, dev_names) -> list[tuple[str, str]]:
    """(phrase, what it opens) for each word Bombadil made (loop/words.py) that still opens something here."""
    found = ((w.phrase, launcher.match(w.phrase, app_list, dev_names)) for w in wordbook.active())
    return [(phrase, action.title) for phrase, action in found if action is not None and action.word == phrase]


def _yours(app_list: list, dev_names) -> list[tuple[str, list[dict]]]:
    """The person's own words, apps, projects and named sessions. (A project's three "claude acme" forms are the
    "claude …" line's.)"""
    listed = [e for e in launcher.entries(app_list, dev_names) if e["words"]]
    apps = [e for e in listed if e["kind"] == "app" and e["name"] != launcher.MAIL_APP]
    projects = [e for e in listed if e["kind"] == "project" or e["kind"] == "session" and "/" in e["name"]]
    out = [
        ("Your words", _cut(_made(app_list, dev_names), lambda w: _row(w[0], f"Opens {w[1]}", w[0]))),
        ("Your apps", _cut(apps, lambda e: _own(e, "Opens it", app_list, dev_names))),
        ("Your projects", _cut(projects, lambda e: _own(
            e, "Its session, or how to start one" if e["kind"] == "project" else "Brings it back",
            app_list, dev_names))),
    ]
    return [(title, rows) for title, rows in out if rows]


def groups(app_list: list | None = None, dev_names=None, live: bool | None = None,
           busy: bool = True) -> list[tuple[str, list[dict]]]:
    """The list as it is on this computer: [(group, [{say, does, fill, terminal}])]. `fill` is "" for a row that
    cannot be pressed: a terminal command, a word something of the person's has taken, or, with `busy` false, one
    that means something only while a task runs."""
    app_list = launcher.known_apps() if app_list is None else app_list
    live = launcher._live() if live is None else live
    out = []
    for title, lines in GROUPS:
        rows = []
        for line in lines:
            if (line.live and not live) or (line.installed and live):
                continue
            say = _spelling(line, app_list, dev_names)
            if say:
                fill = line.fill if say == line.say and line.fill else say.replace("’", "'")
                if line.turn and not busy:
                    fill = ""
                rows.append(_row(say, line.does, fill))
            else:
                rows.append(_row(line.say, TAKEN, ""))
        if rows:
            out.append((title, rows))
    out[-1:-1] = _yours(app_list, dev_names)      # before Help
    out.append((TERMINAL_GROUP, [_row(say, does, "", terminal=True) for say, does in TERMINAL]))
    return out


def card(app_list: list | None = None, dev_names=None, live: bool | None = None,
         busy: bool = True) -> tuple[dict, dict[str, str]]:
    """The "What you can type" card, and what each of its rows puts in the pill."""
    rows, fills = [], {}
    for title, lines in groups(app_list, dev_names, live, busy):
        for line in lines:
            rid = f"c{len(rows) + 1}"
            # "gone" is a row that is dim and cannot be pressed: a taken word, or "why" with no task running. A terminal
            # command is neither "gone" nor pressable, and the card sets it in the terminal's type.
            state = "ok" if line["fill"] or line["terminal"] else "gone"
            row = {"id": rid, "title": line["say"], "sub": line["does"], "section": title, "state": state,
                   "actions": []}
            if line["fill"]:
                row["opens"] = {"kind": "card", "value": rid}
                fills[rid] = line["fill"]
            rows.append(row)
    return ({"type": "list", "id": CARD_ID, "source": SOURCE, "title": TITLE, "layout": "words", "rows": rows,
             "foot": FOOT}, fills)


def _printable(words: str) -> str:
    """An app's title is whatever its app.toml says: one line, and nothing a terminal would act on."""
    return "".join(ch for ch in " ".join(words.split()) if ch.isprintable())


def text(app_list: list | None = None, dev_names=None, live: bool | None = None) -> str:
    """The same list for a terminal."""
    found = [(title, [(_printable(r["say"]), _printable(r["does"])) for r in rows])
             for title, rows in groups(app_list, dev_names, live)]
    width = min(max(len(say) for _, rows in found for say, _ in rows), SAY_WIDTH) + 2
    out = ["Except for the last group, type these in the pill and press Enter. Or hold Super+Space and say one. "
           "None of them needs the AI."]
    for title, rows in found:
        # (a name longer than the column keeps two spaces and does not push every other line out)
        out += ["", title] + [f"  {say.ljust(max(width, len(say) + 2))}{does}" for say, does in rows]
    return "\n".join(out)
