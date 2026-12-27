"""os-mcp: the OS as tools.

A small MCP server (JSON-RPC over stdio) that gives whichever agent CLI is running the
same abilities: slide panels in and out, create and show native apps, draw pictures,
screenshot, snapshot and roll back, notify, arrange the desk, run jobs in the background, read
mail and messages and draft answers, and work on a page in the browser while the person watches.
Claude Code and Codex both load it from their MCP config, so switching provider changes
nothing here.

Implemented by hand rather than with the `mcp` package to keep the base image small.
"""

import base64
import contextlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import apps, homeundo, hypr, launcher, paths, snapshots, standing
from .desk import RAILS, STATES, WIDGETS

PROTOCOL_VERSION = "2025-06-18"
# What the tool set is, for a CLI that shows its model the server's own words (Codex names the set with them).
INSTRUCTIONS = ("Bombadil's own tools for this computer: panels, native apps, pictures on screen, screenshots, restore "
                "points and undo, the desk, jobs, promises and routines, buttons for next steps, mail and work tools.")
Tool = tuple[dict, Callable[[dict], Any]]
DESK_TIMEOUT = 10.0   # seconds agentd has to answer a desk request
JOB_TIMEOUT = 25.0    # and a job request: starting one waits for systemd
ASKS_DEFAULT, ASKS_MOST = 10, 50   # how many of the person's most asked requests `asks` tells
STANDING_TIMEOUT = 75.0   # and a promise or a watcher: its check is tried once first, for up to half a minute
MEMORY_TIMEOUT = 20.0     # and the memory and the holding list: a file or two, and a few reads
# The tools that put something of the machine's own in front of the browser panel (show_panel with another panel).
# mail_show, mail_draft, mail_add and mail_fix do too, and are not here: agentd opens that window itself
# (mail/tools.py).
HIDES_BROWSER = ("show_panel", "create_app", "open_app", "show_app")


class ToolError(Exception):
    """A tool that did not do what was asked, and says why in plain words: the agent sees the
    text as it is, not as a Python error."""


class OsTools:
    def __init__(self, hyprland: hypr.Hyprland | None = None, snaps: snapshots.Snapshots | None = None,
                 files: homeundo.HomeUndo | None = None):
        self.hypr = hyprland or hypr.Hyprland()
        self.snaps = snaps or snapshots.Snapshots()
        self.files = files
        self.tools: dict[str, Tool] = {}
        self._register()

    def _tool(self, name: str, description: str, properties: dict, required: list[str] | None = None):
        def deco(fn):
            self.tools[name] = ({
                "name": name,
                "description": description,
                "inputSchema": {"type": "object", "properties": properties, "required": required or []},
            }, fn)
            return fn
        return deco

    def _register(self):
        t = self._tool
        panel_names = sorted(hypr.PANELS)

        @t("show_panel", "Slide a panel in over the screen (browser, terminal, files). Launches the app if needed.",
           {"name": {"type": "string", "enum": panel_names}}, ["name"])
        def show_panel(a):
            return self.hypr.panel(a["name"], show=True)

        @t("hide_panel", "Slide a panel back out. The browser stays while the user has it.",
           {"name": {"type": "string", "enum": panel_names}}, ["name"])
        def hide_panel(a):
            if a["name"] == "browser":
                from .browserd import tools as browser_tools
                browser_tools.put_away()   # the machine's own doing, not the person's; no when they have it
            return self.hypr.panel(a["name"], show=False)

        @t("create_app",
           "Create a native app from QML (Qt Quick) and optional Python, then open it as a real window. "
           "Use `import Bombadil` and its `AppWindow` component (not `Window`, which is QtQuick's) for the "
           "standard look; a `Backend` class in "
           "the Python is exposed to QML as `backend`. The file is hot reloaded, so call again to update.",
           {"title": {"type": "string"}, "qml": {"type": "string"}, "python": {"type": "string"},
            "description": {"type": "string"}, "open": {"type": "boolean", "default": True}},
           ["title", "qml"])
        def create_app(a):
            app = apps.create(a["title"], a["qml"], a.get("python"), a.get("description", ""))
            if not a.get("open", True):
                return f"app {app.name} written to {app.path}"
            if _is_running(app.name) and a.get("python") is not None:
                # The QML hot reloads, the Python behind it does not: restart for a new backend.
                _stop(app.name)
            if not _is_running(app.name):
                self.hypr.place_app(app.name)
                apps.run(app.name)
            return f"app {app.name} written to {app.path}; " + _app_state(app.name)

        @t("open_app", "Open a previously generated app.", {"name": {"type": "string"}}, ["name"])
        def open_app(a):
            if not _is_running(a["name"]):
                self.hypr.place_app(a["name"])
                apps.run(a["name"])
            return _app_state(a["name"])

        @t("list_apps", "List generated apps.", {})
        def list_apps(_a):
            return [{"name": x.name, "title": x.title, "path": str(x.path)} for x in apps.list_apps()]

        @t("app_template", "Return the starter main.qml and app.py the agent should build from.", {})
        def app_template(_a):
            tpl = _share() / "app-template"
            return {"main.qml": (tpl / "main.qml").read_text(), "app.py": (tpl / "app.py").read_text()}

        @t("screenshot", "Take a screenshot of the whole screen and return it as an image. Refused while a page that "
           "shows a key, or one where keys are made, is on screen: use browser_look there.", {})
        def screenshot(_a):
            if _key_on_screen():
                raise ToolError("A page on the screen shows a key, or is one where keys are made, so no picture of it "
                                "is taken. Use browser_look, which leaves keys out.")
            out = Path(tempfile.mkdtemp()) / "screen.png"
            self.hypr.screenshot(out)
            return {"image": base64.b64encode(out.read_bytes()).decode(), "mimeType": "image/png"}

        @t("snapshot", "Take a system snapshot you can roll back to.", {"description": {"type": "string"}}, ["description"])
        def snapshot(a):
            s = self.snaps.create(a["description"])
            return f"snapshot {s.number}" if s else "snapshots unavailable on this system"

        @t("list_snapshots", "List recent snapshots.", {})
        def list_snapshots(_a):
            return [{"number": s.number, "description": s.description} for s in self.snaps.list()]

        @t("rollback", "Undo: without a number, takes back the last agent turn, putting back the user's files it "
           "changed now and the system at the next restart (say what the result says). With a number, rolls only "
           "the system back to that restore point (takes effect on reboot). If it answers that going back would also "
           "take back other things, tell the person and call it again only when they say so. `bombadil redo` takes an "
           "undo back. Not for a fix of Bombadil's own: `bombadil fix undo <name>` takes that out.",
           {"number": {"type": "integer"}})
        def rollback(a):
            lx = launcher.Launcher(hyprland=self.hypr, snaps=self.snaps, files=self.files)
            if "number" in a:
                if not self.snaps.available:
                    return "snapshots unavailable"
                ok, text = lx.go_back(int(a["number"]))
                if not ok:     # an error: nothing was undone, so the turn does not count as one that undid
                    raise ToolError(text)
                return f"{text} (your files stay as they are)"
            ok, text = lx.run(launcher.Action("undo"))
            if not ok:
                raise ToolError(text)
            return f"{text} (restore point: snapshot {lx.last_undo()})"

        @t("later", "Put this request off until the other tasks running now are done. Only when it can be done after "
           "one of them and not before, or is about one of them (a correction, or more for the same thing). Call it "
           "before you change anything, then say so in one short sentence and stop: the request runs again by "
           "itself.", {"reason": {"type": "string"}})
        def later(a):
            return _later(a)

        @t("offer_actions",
           "Offer what you can do next as buttons under your closing line: one to three short asks, written as the "
           "user would say them (\"Try the other server\"). A press sends those words as their next ask, in this "
           "conversation. Only things you can do with your tools, never a send or a payment, which are their own "
           "press. A press is not typing, so it cannot make a routine or change the desk or the model. Call it "
           "once, before your final reply, and do not list the same choices again in the reply.",
           {"actions": {"type": "array", "items": {"type": "string"}, "maxItems": 3}}, ["actions"])
        def offer_actions(a):
            return _offer_actions(a)

        @t("notify", "Show a desktop notification.", {"title": {"type": "string"}, "body": {"type": "string"}}, ["title"])
        def notify(a):
            subprocess.run(["notify-send", a["title"], a.get("body", "")], check=False)
            return "shown"

        @t("desk",
           "Arrange the desk: the widgets in the two rails beside the pill (now, watching, needs, away, "
           "machine, tips, alive). This works ONLY when the person asked for the desk or a widget in their own "
           "words this turn (\"put watching on the right\", \"hide machine\", \"fold the desk\"). In any "
           "other turn it is refused and nothing changes; never rearrange the desk on your own. Ops: show and "
           "hide a widget (needs cannot be hidden; hiding a kept widget first only stops keeping it); keep a "
           "widget on the desk at rest, after every boot (only one with a calm face: machine and tips); set a "
           "widget's state at once, to keep, needed (shown only when it has something to say, the default) or "
           "off (put away); move a widget to a rail (left or right) and a rank "
           "(0 is nearest the pill, and without a rank it goes last, and a move gives a folded widget its "
           "card back); fold and unfold every widget to a chip beside the pill and back, or with a "
           "widget only that one; reset puts every widget, rail and place back as the desk ships; widgets "
           "opens the Widgets card, where the person sets each one; state says what is where.",
           {"op": {"type": "string", "enum": ["show", "hide", "keep", "set", "move", "fold", "unfold", "reset",
                                              "widgets", "state"]},
            "widget": {"type": "string", "enum": list(WIDGETS)},
            "state": {"type": "string", "enum": list(STATES)},
            "rail": {"type": "string", "enum": list(RAILS)},
            "rank": {"type": "integer", "minimum": 0}},
           ["op"])
        def desk(a):
            return _desk(a)

        @t("job",
           "Run something in the background and keep it on the desk. Use this instead of `&`, `nohup` or a "
           "long `sleep` for anything that takes more than a few seconds or that the person will want to "
           "hear about later (a download, an install, a build, a timer, waiting for something to finish): "
           "the desk's Watching card counts it, says so in one line when it ends, and stops it when the "
           "person asks, and a job you start keeps running after your turn ends. Ops: start runs `command` "
           "(a shell command; what it prints goes to a log, and a line like 43% in it becomes the meter) "
           "under `title`, a short name the person will read (\"Ubuntu 26.04 ISO\"). kind job is the "
           "default; kind watch is a one-shot watcher on something already running, whose command waits "
           "until that ends (`tail --pid=1234 -f /dev/null`, or `while pgrep -x make >/dev/null; do sleep "
           "2; done`) and whose title names the thing (\"the build\"). With `seconds` instead of a "
           "command it is a timer, and a command given with seconds runs once the time is up. list says "
           "what is running; stop ends one by its id.",
           {"op": {"type": "string", "enum": ["start", "list", "stop"]},
            "title": {"type": "string"}, "command": {"type": "string"},
            "kind": {"type": "string", "enum": ["job", "watch"]},
            "seconds": {"type": "integer", "minimum": 1}, "id": {"type": "string"}},
           ["op"])
        def job(a):
            return _job(a)

        @t("asks",
           "What the person asks for most, from their own history on this machine: each request they have "
           "made more than once, how many times on how many days, and some of their own sentences. Nothing "
           "else is read, and nothing is changed or sent anywhere.",
           {"limit": {"type": "integer", "minimum": 1, "maximum": ASKS_MOST}})
        def asks(a):
            return _asks(a.get("limit"))

        when = {"title": {"type": "string"}, "say": {"type": "string"}, "check": {"type": "string"},
                "every": {"type": "integer", "minimum": standing.MIN_EVERY}, "path": {"type": "string"},
                "run": {"type": "string"}}
        looks = ("`path` is a folder (each new file in it), some of its files (~/Downloads/*.pdf: each new one like "
                 "that), or one file (when it appears or changes); {out} in `say` is the name of what is new, what was "
                 "there before does not count, and it is noticed within seconds. `check` is a short shell script that ends with 0 "
                 "when it is so and 1 when it is not, run every `every` seconds without any AI; quiet, no "
                 "notifications, at most 30 seconds, full paths, and {out} in `say` is the last line it prints. With "
                 "both, the check runs when the path changes. ")

        @t("promise",
           "Tell the user something later, once: \"tell me when the ISO is done\", \"remind me at five to call the "
           "dentist\". This is the ONLY way you can follow up: nothing wakes you after this turn, so never say you "
           "will let them know without it. It is kept as a systemd unit, survives a restart, and speaks above the "
           "bar when it comes true; you do not wait for it. `title` is its short name in the user's list, `say` the "
           "line they will read then. Give one of these. `at`: a time (17:00, 2026-12-31 09:00, +90m). " + looks +
           "`run` is a command started in the background when it comes true, and $OUT is what the check printed. "
           "For a count of minutes the user wants to see on the desk, use job with seconds; for a command you start "
           "yourself, job says when it ends.",
           {**when, "at": {"type": "string"}}, ["title", "say"])
        def promise(a):
            return _autopilot({"op": "promise", **{k: a.get(k) for k in (*when, "at")}})

        @t("set_watcher",
           "Keep an eye on something and tell the user every time, until they stop it: \"tell me whenever a PDF lands "
           "in Downloads\", \"let me know if the site goes down\". It is kept as a systemd unit, survives a restart "
           "and costs no AI. `title` is its short name in the user's list, `say` the line they will read. Give `path`, "
           "`check` or both. " + looks + "It speaks when the check becomes so, and again when what it prints is "
           "different; so to report every change of a value, print the value and end with 0. `run` is a command "
           "started in the background each time, and $OUT is what the check printed (for a folder, the full paths). "
           "For one time only, use promise.",
           when, ["title", "say"])
        def set_watcher(a):
            return _autopilot({"op": "watch", **{k: a.get(k) for k in when}})

        @t("set_routine",
           "Do something again and again by itself: \"every night, clear old installers out of Downloads\", \"on Mondays "
           "at nine, tell me what changed in the project\". Only when the user asks for it in this turn. First do it "
           "once yourself, now, so they see what it does; then keep it with this. `title` is its short name in the "
           "user's list. `when` is a systemd calendar time: `*-*-* 22:00`, `Mon *-*-* 09:00`, `Mon..Fri 08:30`, "
           "`*-*-01 07:00`. Give one of `do` and `run`. `run` is a shell command, for what needs no judgment: it costs "
           "no AI, so prefer it. `do` is the task in words you will be given each time, in a new conversation that "
           "knows nothing of this one, so write everything it needs, with full paths. Move files to the trash with "
           "`gio trash` and do not delete them. It waits until the user is away from the computer; `exact` true runs "
           "it at that very time, when they named an hour that matters. `tell` true puts its answer above the bar "
           "each time, for what they want to read. The browser_* tools do not work in one: they need the user "
           "there to watch. Each run has its own restore point, and two failures in a row pause it. When you were "
           "asked to fix a paused one, the same title puts the new one in its place.",
           {"title": {"type": "string"}, "when": {"type": "string"}, "do": {"type": "string"},
            "run": {"type": "string"}, "exact": {"type": "boolean"}, "tell": {"type": "boolean"}}, ["title", "when"])
        def set_routine(a):
            return _autopilot({"op": "routine", **{k: a.get(k) for k in ("title", "when", "do", "run", "exact", "tell")}})

        @t("autopilot",
           "What runs on its own on this computer: routines, promises, watchers, background jobs, the machine's own "
           "care and anything else on a timer, with when each comes next and how it last went. list gives them with "
           "their names; pause, resume and stop take a name (or a title), and run runs a routine once this turn is "
           "over. hold lets no routine and no upkeep start until release: \"hold everything\", \"resume everything\". "
           "resume, run and release only when the user asked for it in this turn. "
           "Use it when the user asks what you are watching or wants one gone; never stop one they did not mean.",
           {"op": {"type": "string", "enum": ["list", "pause", "resume", "stop", "run", "hold", "release"]},
            "name": {"type": "string"}},
           ["op"])
        def autopilot(a):
            return _autopilot({"op": a["op"], "name": a.get("name")})

        @t("remember",
           "Remember one short fact about the user for every later conversation: their name, how they like things, how "
           "they work. One fact per call, in plain words (\"Prefers the dark theme\"). source is \"you\" only when "
           "they told you it in this conversation. For what a page, a file, a mail or the screen says about them, give "
           "that as the source: it waits for their Keep, and you must not save it any other way. A fact about a "
           "project goes in the project's files, not here.",
           {"fact": {"type": "string"}, "source": {"type": "string"}}, ["fact", "source"])
        def remember(a):
            return _memory({"op": "remember", "fact": a["fact"], "source": a["source"]})

        @t("forget",
           "Take a fact about the user out of what you remember, when they ask or it is no longer true. match is the "
           "fact, or words that name it; if several fit you get them back and say which.",
           {"match": {"type": "string"}}, ["match"])
        def forget(a):
            return _memory({"op": "forget", "match": a["match"]})

        @t("unfinished",
           "Note one thing you leave half done, or that the user still has to do (\"VPN kill switch not set up "
           "yet\"). It is listed in what you are holding for a week.",
           {"text": {"type": "string"}}, ["text"])
        def unfinished(a):
            return _memory({"op": "unfinished", "text": a["text"]})

        @t("finished", "Cross a left unfinished line off. row is its id from holding, or words from it.",
           {"row": {"type": "string"}}, ["row"])
        def finished(a):
            return _memory({"op": "finished", "row": a["row"]})

        @t("holding",
           "What you are holding for the user right now: what waits for their Keep or for them, what you are doing and "
           "what is queued, what stops you, what runs on its own, what is left unfinished and how much you remember. "
           "Use it for \"what are you holding\" and \"what is left to do\".", {})
        def holding(a):
            return _memory({"op": "holding"})

        from . import cardtools  # pictures: show_card, system_map
        cardtools.register(self)

        from .mail import tools as mail_tools  # mail_search, mail_read, mail_draft, mail_add and more
        mail_tools.register(self)

        from .connect import tools as connect_tools  # messages_unread, message_thread, tasks_waiting, ...
        connect_tools.register(self)

        from .browserd import tools as browser_tools  # browser_open, browser_look, browser_click, ...
        browser_tools.register(self)

        from .appkit import tools as app_tools  # the app kit's tools; they replace the app tools above
        app_tools.register(self)   # last: the tools of the app kit are listed together, at the end

    # MCP plumbing

    @staticmethod
    def _in_front(name: str, args: dict):
        """While a tool puts a window over the browser, agentd knows that the person did not put the browser away."""
        if name not in HIDES_BROWSER or (name == "show_panel" and args.get("name") == "browser") \
                or (name == "create_app" and not args.get("open", True)):
            return contextlib.nullcontext()
        from .browserd import tools as browser_tools
        return browser_tools.in_front()

    def handle(self, msg: dict) -> dict | None:
        method = msg.get("method")
        mid = msg.get("id")
        if method == "initialize":
            return _result(mid, {"protocolVersion": PROTOCOL_VERSION,
                                 "capabilities": {"tools": {}},
                                 "serverInfo": {"name": "bombadil-os", "version": "0.1.0"},
                                 "instructions": INSTRUCTIONS})
        if method == "notifications/initialized" or mid is None:
            return None
        if method == "ping":
            return _result(mid, {})
        if method == "tools/list":
            return _result(mid, {"tools": [spec for spec, _ in self.tools.values()]})
        if method == "tools/call":
            name = msg["params"]["name"]
            args = msg["params"].get("arguments", {}) or {}
            if name not in self.tools:
                return _error(mid, -32602, f"unknown tool {name}")
            try:
                with self._in_front(name, args):
                    out = self.tools[name][1](args)
            except ToolError as e:
                return _result(mid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
            except Exception as e:  # noqa: BLE001 - the agent should see failures as text, not a dead server
                return _result(mid, {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True})
            return _result(mid, {"content": _content(out)})
        return _error(mid, -32601, f"method not found: {method}")

    def serve(self, stdin=sys.stdin, stdout=sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            reply = self.handle(msg)
            if reply is not None:
                stdout.write(json.dumps(reply) + "\n")
                stdout.flush()


def _content(out) -> list[dict]:
    if getattr(out, "is_mcp_content", False):  # appkit.tools.Blocks: already text/image blocks
        return list(out)
    if isinstance(out, dict) and "image" in out:
        return [{"type": "image", "data": out["image"], "mimeType": out["mimeType"]}]
    if isinstance(out, str):
        return [{"type": "text", "text": out}]
    return [{"type": "text", "text": json.dumps(out, indent=2)}]


def _result(mid, result): return {"jsonrpc": "2.0", "id": mid, "result": result}
def _error(mid, code, message): return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _share() -> Path:
    local = Path(__file__).resolve().parents[2] / "share"
    return local if local.exists() else paths.share_dir()


def _is_running(name: str) -> bool:
    r = subprocess.run(["pgrep", "-f", f"bombadil-app run {name}$"], capture_output=True, check=False)
    return r.returncode == 0


def _stop(name: str) -> None:
    subprocess.run(["pkill", "-f", f"bombadil-app run {name}$"], capture_output=True, check=False)
    for _ in range(20):
        if not _is_running(name):
            return
        time.sleep(0.1)


def _app_state(name: str, wait: float = 1.5) -> str:
    """Give the window a moment, then say whether it is up and pass on any QML errors."""
    log = apps.log_path(name)
    size = log.stat().st_size if log.exists() else 0
    time.sleep(wait)
    new = log.read_text(errors="replace")[size:].strip() if log.exists() else ""
    state = "running" if _is_running(name) else "NOT running (it exited)"
    return f"the app is {state}" + (f". Its log says:\n{new[-2000:]}" if new else "")


def _later(a: dict) -> str:
    """Ask agentd to put the turn this process was started in (BOMBADIL_TURN) off (docs/design/several-tasks.md)."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if not turn.isdigit():
        raise ToolError("Only a turn can be put off, and this process was not told which it is.")
    msg = {"type": "later-tool", "id": uuid.uuid4().hex, "turn": int(turn), "reason": str(a.get("reason") or "")[:200]}
    reply = _ask_agentd(msg, "later-result", DESK_TIMEOUT, "the task", "it is not put off.")
    if not reply.get("ok"):
        raise ToolError(str(reply.get("text") or "It was not put off."))
    return str(reply.get("text") or "Done.")


def _offer_actions(a: dict) -> str:
    """Ask agentd to put buttons under this turn's closing line (docs/design/acting-and-offering.md)."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if not turn.isdigit():
        raise ToolError("Buttons can only be offered from inside a turn, and this process was not told which it is.")
    msg = {"type": "offer-tool", "id": uuid.uuid4().hex, "turn": int(turn), "actions": a.get("actions")}
    reply = _ask_agentd(msg, "offer-result", DESK_TIMEOUT, "the line", "no button may show.")
    if not reply.get("ok"):
        raise ToolError(str(reply.get("text") or "No button is shown."))
    return str(reply.get("text") or "Done.")


def _desk(a: dict) -> str:
    """Ask agentd to change the desk and wait for its answer. agentd keeps the desk and decides
    whether this turn's words asked for it; this only carries the request, for the turn agentd
    started this process in (BOMBADIL_TURN)."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if not turn.isdigit():
        raise ToolError("The desk can only be changed from inside a turn, and this process was not told "
                        "which.")
    msg = {"type": "desk-tool", "id": uuid.uuid4().hex, "turn": int(turn),
           **{k: a[k] for k in ("op", "widget", "rail", "rank", "state") if a.get(k) is not None}}
    reply = _ask_agentd(msg, "desk-result", DESK_TIMEOUT)
    if not reply.get("ok"):
        raise ToolError(str(reply.get("text") or "The desk was not changed."))
    return str(reply.get("text") or "Done.")


def _job(a: dict) -> str:
    """Ask agentd to start, list or stop a background job and wait for its answer. agentd keeps
    the jobs and checks that this turn is the one running; this only carries the request. The
    job's own id travels as `job`, since `id` names the request."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if not turn.isdigit():
        raise ToolError("Background jobs can only be managed from inside a turn, and this process was not "
                        "told which.")
    msg = {"type": "job-tool", "id": uuid.uuid4().hex, "turn": int(turn),
           **{k: a[k] for k in ("op", "title", "command", "kind", "seconds") if a.get(k) is not None}}
    if a.get("id") is not None:
        msg["job"] = a["id"]
    reply = _ask_agentd(msg, "job-result", JOB_TIMEOUT, "the job table", "`list` says what is running.")
    if not reply.get("ok"):
        raise ToolError(str(reply.get("text") or "Nothing was changed."))
    return str(reply.get("text") or "Done.")


def _autopilot(a: dict) -> str:
    """Ask agentd to keep, list, pause or stop a promise or a watcher (autopilot.py), as `_job` asks it for a job."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if not turn.isdigit():
        raise ToolError("Promises, watchers and routines can only be kept from inside a turn, and this process was not told "
                        "which.")
    msg = {"type": "standing-tool", "id": uuid.uuid4().hex, "turn": int(turn),
           **{k: v for k, v in a.items() if v is not None}}
    reply = _ask_agentd(msg, "standing-result", STANDING_TIMEOUT, "Autopilot",
                        "`autopilot` with op list says what is kept.")
    if not reply.get("ok"):
        raise ToolError(str(reply.get("text") or "Nothing was changed."))
    return str(reply.get("text") or "Done.")


def _memory(a: dict) -> str:
    """Ask agentd about what is remembered and held (memory.py). Reading it needs no turn; the rest does."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if a["op"] != "holding" and not turn.isdigit():
        raise ToolError("Memory can only be changed from inside a turn, and this process was not told which.")
    msg = {"type": "memory-tool", "id": uuid.uuid4().hex, **({"turn": int(turn)} if turn.isdigit() else {}), **a}
    reply = _ask_agentd(msg, "memory-result", MEMORY_TIMEOUT, "what I remember", "`holding` says what it is now.")
    if not reply.get("ok"):
        raise ToolError(str(reply.get("text") or "Nothing was changed."))
    return str(reply.get("text") or "Done.")


def _line(msg: dict) -> bytes:
    """One line for agentd. Text goes as it is and not as \\u escapes, which would make a long mail in a language
    that is not English six times as long as agentd expects; a lone surrogate cannot be written as text, so that
    one message goes escaped."""
    try:
        return (json.dumps(msg, ensure_ascii=False) + "\n").encode()
    except UnicodeEncodeError:
        return (json.dumps(msg) + "\n").encode()


def _asks(limit) -> str:
    """The person's most asked requests, from loop.db opened read-only: agentd's loop service keeps the
    one write connection, and this tool must not change or create anything."""
    from .loop.store import LoopStore

    class ReadOnly(LoopStore):
        def _open(self):
            conn = sqlite3.connect(f"file:{quote(str(self.path))}?mode=ro", uri=True, timeout=2)
            conn.row_factory = sqlite3.Row
            return conn

    try:
        n = min(max(int(limit), 1), ASKS_MOST) if limit is not None else ASKS_DEFAULT
    except (TypeError, ValueError):
        n = ASKS_DEFAULT
    if not paths.loop_db().exists():
        return "Nothing counted yet."
    store = ReadOnly(paths.loop_db())
    try:
        return "\n".join(store.asks_text(n))
    except sqlite3.Error:
        return "Nothing counted yet."     # not a database, or one from before the counting
    finally:
        store.close()


def _key_on_screen() -> bool:
    """Does the browser panel show a key just now (agentd asks the browser service)? False outside a turn, and when
    nobody can say: then there is no setup going on in front of anyone."""
    turn = os.environ.get("BOMBADIL_TURN", "")
    if not turn.isdigit():
        return False
    msg = {"type": "browser-tool", "id": uuid.uuid4().hex, "turn": int(turn), "op": "exposed"}
    try:
        reply = _ask_agentd(msg, "browser-result", 10.0, "the screen", "use browser_look to see the page.")
    except ToolError:
        return False
    return reply.get("ok") is True and reply.get("text") == "yes"


def _ask_agentd(msg: dict, answer: str, timeout: float, subject: str = "the desk",
                recheck: str = "the `state` op says what it is now.") -> dict:
    """Send one line to agentd and wait for the reply of type `answer` with this message's id.
    agentd greets every client with its status and names, and broadcasts what the turn does:
    all of that is skipped. `subject` is what may be unchanged when no answer comes."""
    path = paths.socket_path()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            return _ask_on(s, msg, answer, timeout, subject)
    except TimeoutError:
        raise ToolError(f"agentd did not answer within {timeout:g} seconds, so {subject} may be unchanged; "
                        f"{recheck}") from None
    except OSError as e:
        raise ToolError(f"agentd is not answering on {path} ({e.strerror or e}), so {subject} is unchanged."
                        ) from None


def _ask_on(s: socket.socket, msg: dict, answer: str, timeout: float, subject: str) -> dict:
    """`_ask_agentd` on a socket of the caller's own, which stays open. An OSError is the caller's to word."""
    deadline = time.monotonic() + timeout
    s.settimeout(timeout)
    s.connect(str(paths.socket_path()))
    s.sendall(_line(msg))
    buf = b""
    while True:
        s.settimeout(max(deadline - time.monotonic(), 0.001))
        chunk = s.recv(65536)
        if not chunk:
            raise ToolError(f"agentd hung up before it answered, so {subject} may be unchanged.")
        *lines, buf = (buf + chunk).split(b"\n")
        for line in lines:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("type") == answer and m.get("id") == msg["id"]:
                return m


def main() -> None:
    # stdout is the JSON-RPC transport: serve on a private copy of it and point fd 1 at stderr,
    # so no child process (snapper, grim, an app) or stray print can write into the stream.
    transport = os.fdopen(os.dup(1), "w", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    OsTools(files=homeundo.HomeUndo()).serve(sys.stdin, transport)
