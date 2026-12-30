"""The pill is also the launcher: a small exact list of words that never wait for the model.

Typing an app's name, a panel's name ("browser", or an alias people already use: "chrome"),
or one of a few commands ("undo", "stop", "history", "wifi", "desk", "brain", "tips", "why is this here?")
is handled here, by agentd, in a fraction of a second and offline. So are the desk's widgets, but
only with a verb ("show machine", "hide now", "keep machine on the desk"): a bare "now" or "away" is an
ordinary word for the agent. "widgets" opens the card where each widget is kept, shown when needed or
put away. Mail is one more app with its own words ("mail", "email", "inbox"): the Mail window opens on
every inbox at once, and the service behind it is asked, never waited for. Messages and connections have
words too ("slack", "unread", "connections", "connect linear"), and so has the day ("today", "connect calendar"):
they open a card or start a setup, which agentd does, since the connection service is asked there and never waited for.
And so has the computer itself: "this computer" and "will my wifi work" are answered with its picture (sysmap,
hardware.py), "lock", "sleep", "brighter" and "power saver" do what they say, and "set a password" opens the one place
it can be typed.
Everything else goes to the agent. The list is deliberately exact (after lowercasing and
trimming, with an optional "open"/"close" in front): a parser that guesses would give the machine
two brains that sometimes disagree.

`match()` decides; `Launcher` does the work by calling Hyprland, the apps, snapper and the
brain directly. Every action returns one plain sentence for the line above the pill. The
brain's words are about what is in front of you (brain/this.py) and are answered from its
index, never by a model; when the brain is not there, they say so rather than wait for it.

The last thing tried is words.toml, the phrases Bombadil made from what the person keeps asking
("my passwords" opens Passwords). A word can only open an app or show a panel, and it never
takes the place of a name the machine already has.
"""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import (
    apps,
    browser,
    changes,
    config,
    dev,
    hardware,
    homeundo,
    hypr,
    models,
    notes,
    paths,
    procs,
    recovery,
    remote,
    running,
    snapshots,
    sysmap,
    version,
)
from .brain import client as brain_client
from .brain import this
from .connect.cardmake import SERVICE_TITLES
from .connect.protocol import CALENDAR, SERVICES
from .desk import WIDGETS, Desk
from .loop import words as wordbook  # not "words": _lookup and entries() have locals of that name
from .mail import client as mail_client

PANEL_WORDS = {
    "browser": ["browser", "web browser", "web", "chrome", "chromium", "google", "internet"],
    "terminal": ["terminal", "console", "shell"],
    "files": ["files", "file manager", "folders", "my files"],
}
PANEL_TITLES = {"browser": "the browser", "terminal": "the terminal", "files": "Files"}
# The desk's widgets (desk.py has the table), each answering to its id and its words.
WIDGET_WORDS = {w.id: list(dict.fromkeys((w.id, *w.words))) for w in WIDGETS.values()}
WIDGET_TITLES = {w.id: w.title for w in WIDGETS.values()}

# Checked before app names: these must always mean the same thing.
CORE_COMMANDS = {
    "stop": ["stop", "cancel", "stop it", "stop that"],
    "undo": ["undo", "undo that", "undo it", "undo the last change"],
    "redo": ["redo", "redo that", "redo it", "redo the last change"],
    "history": ["history", "rewind"],
    "hide": ["hide", "hide it", "hide that", "hide everything", "put it away", "put that away"],
    "desk": ["desk"],
    "widgets": ["widgets", "my widgets", "the widgets", "show widgets", "show my widgets", "show the widgets",
                "open widgets", "open my widgets", "open the widgets"],
    # The reading panel (conversation.py): past asks and whole answers. ("history" is taken: it is Rewind's.)
    "chat": ["chat", "the chat", "open chat", "open the chat", "show chat", "show the chat", "conversation",
             "open the conversation", "show the conversation"],
    "closechat": ["close chat", "close the chat", "hide chat", "hide the chat", "close the conversation"],
    "lock": ["lock", "lock screen", "lock the screen"],
    "sleep": ["sleep", "go to sleep", "suspend"],
    "restart": ["restart", "reboot", "restart the computer"],
    "shutdown": ["shut down", "shutdown", "power off", "poweroff"],
    # The disk's recovery key (docs/architecture/recovery.md): the card on the desktop. agentd does these itself.
    "newkey": ["new recovery key", "make a new recovery key"],
    "showkey": ["recovery key", "show recovery key", "show my recovery key", "my recovery key"],
}
# Choose Claude's model and how hard it thinks (agentd does it; it is a setting, not a turn, and it is kept). Checked
# with the core commands. "model" opens the AI card, where both are picked with the pointer. ("think harder" is not
# here: it is kept for redoing one answer.)
MODEL_WORDS = {m: [f"use {m}", f"switch to {m}", f"use claude {m}"] for m in config.CLAUDE_MODELS}
MODEL_WORDS["opus"].append("opus please")          # ("haiku please" asks for a poem, so no model has it by that rule)
MODEL_WORDS["sonnet"] += ["sonnet please", "back to sonnet"]
MODEL_TITLES = models.TITLES


def _effort_words(name: str) -> list[str]:
    return [f"effort {name}", f"{name} effort", f"set effort to {name}", f"set the effort to {name}"]


EFFORT_WORDS = {level: _effort_words(level) for level in (config.DEFAULT_EFFORT, *config.EFFORTS)}
EFFORT_WORDS["xhigh"] += _effort_words("extra high")
MODEL_CARD_WORDS = {"modelcard": ["model", "models", "model and effort", "which model", "what model", "change model",
                                  "choose model", "change the model", "effort", "change effort", "choose effort"]}

# Checked after the core commands and before app names: the brain's words, about what is
# in front of you. "brain" opens the Brain on it; the questions answer in the line.
BRAIN_COMMANDS = {
    "brain": ["brain", "the brain", "open the brain", "show the brain", "open brain", "show brain"],
    "whyhere": ["why is this here", "where did this come from", "where is this from", "who made this",
                "what made this"],
}
# The Tips app (a kit app that ships with Bombadil, docs/TIPS.md): what to ask, shown in action. Checked after
# the core commands and before app names and the desk's widget words, so "show tips" opens the app whatever an
# app of yours is called and although Tips is also a widget on the desk (APP_WIDGETS below keeps the desk out of
# its open words). Only these whole sentences: "help me write a poem" and "what can you do about my disk" are for
# the agent.
TIPS_COMMANDS = {
    "tips": ["tips", "the tips", "open tips", "show tips", "open the tips", "show the tips", "what can you do",
             "what can I ask", "help"],
}
# The one list of what runs on its own (autopilot.py); agentd draws it. "pause", "resume" and "stop" with the name
# of something in that list act on it (`_kept_action`); with any other word they are for the agent.
AUTOPILOT_COMMANDS = {
    "autopilot": ["autopilot", "the autopilot", "open autopilot", "show autopilot", "what are you watching",
                  "what are you watching for me", "what runs on its own", "what is running on its own",
                  "what do you do on your own", "promises", "my promises", "what did you promise", "reminders",
                  "my reminders", "watchers", "my watchers"],
}
AUTOPILOT_CLAIMED = frozenset({"autopilot"})       # apps.CLAIMED has it too: no app of yours can be called that
# What it is holding (what waits, what it does, what runs on its own), and what it knows about you (memory.py).
HOLDING_COMMANDS = {"holding": ["what are you holding", "holding"]}
HOLDING_CLAIMED = frozenset({"holding"})           # apps.CLAIMED has it too
MEMORY_COMMANDS = {"memory": ["what do you know about me", "what do you remember about me", "what do you remember"]}
# "hold everything" lets nothing start by itself until "resume everything" (autopilot.Autopilot.hold).
HOLD_WORDS = {"hold": ["hold everything", "pause everything", "put everything on hold", "hold all"],
              "release": ["resume everything", "unpause everything", "release everything", "resume all"]}
# (the words, what they do, whether they can only mean something in that list)
KEPT_VERBS = ((("stop watching", "forget"), "stop", True), (("pause",), "pause", False),
              (("resume", "unpause"), "resume", False), (("stop", "cancel"), "stop", False),
              (("run",), "run", False))           # a routine, now
# Signing in to the AI, and switching which AI runs the machine; agentd does these itself.
SIGNIN_WORDS = ["sign in", "log in", "login", "signin", "sign in again", "log in again", "sign me in",
                "log me in"]
PROVIDER_WORDS = {"claude": ["claude", "claude code", "anthropic"],
                  "codex": ["codex", "openai codex", "openai", "chatgpt"]}
PROVIDER_VERBS = ("use", "switch to", "change to", "sign in to", "log in to", "sign into", "log into",
                  "sign in with", "log in with")
# Resting the AI by hand and ending it ("pause claude", "resume the ai"; agentd does these itself).
# "the AI" is whichever one runs the machine. "use claude" ends a pause too (it is in PROVIDER_VERBS).
REST_VERBS = ("pause", "resume")
REST_TARGETS = {**PROVIDER_WORDS, "ai": ["the ai", "ai"]}
REST_TITLES = {"claude": "Claude", "codex": "Codex", "ai": "the AI"}
# The card of everything that can be typed (commands.py). Checked before the coding sessions' words, so a project
# called "commands" does not stand in for it; an app of yours of that name wins. "?" alone opens it too (`match`).
COMMANDS_WORDS = {"commands": ["commands", "all commands", "what can i type", "what can i say", "bombadil help"]}
COMMANDS_TITLE = "All commands"
# `bombadil <this>` typed in the pill does what the word does. Only these exact spellings: any other line that starts
# with "bombadil" is for the agent ("bombadil restart" may well mean Bombadil, not the computer). So is a question
# ("bombadil undo?" asks about undo), unless what it names only answers (TERMINAL_ASKED).
TERMINAL_SPELLINGS = {
    "remote": "remote", "remote status": "remote status", "remote stop": "remote stop", "undo": "undo",
    "redo": "redo", "stop": "stop", "history": "history", "signin": "sign in",
    "provider claude": "use claude", "provider codex": "use codex", "model": "model", "autopilot": "autopilot",
    "autopilot list": "autopilot", "autopilot hold": "hold everything", "autopilot release": "resume everything",
    "dev list": "sessions", "commands": "commands", "settings": "settings",
    **{f"model {name}": f"use {name}" for name in config.CLAUDE_MODELS},
    **{f"effort {level}": f"effort {level}" for level in (config.DEFAULT_EFFORT, *config.EFFORTS)},
}
TERMINAL_ASKED = ("commands", "remote status")
# Checked after app and panel names, so an app you made called "Sound" wins.
UTILITY_COMMANDS = {
    "wifi": ["wifi", "wi-fi", "wi fi", "network", "networks"],
    "bluetooth": ["bluetooth"],
    # What "this computer" says to say when a radio is off. Here and not for the agent: with the Wi-Fi off it hears
    # nothing.
    "wifi_on": ["turn wi-fi on", "turn wifi on", "turn on wi-fi", "turn on wifi", "turn the wi-fi on",
                "turn the wifi on", "turn on the wi-fi", "turn on the wifi", "wi-fi on", "wifi on"],
    "bluetooth_on": ["turn bluetooth on", "turn on bluetooth", "bluetooth on"],
    "sound": ["sound", "volume", "audio"],
    "volume_up": ["volume up", "louder", "turn it up", "turn the volume up", "turn up the volume"],
    "volume_down": ["volume down", "quieter", "turn it down", "turn the volume down", "turn down the volume"],
    "mute": ["mute", "mute the sound", "mute the volume"],
    "unmute": ["unmute", "unmute the sound", "unmute the volume"],
    "brightness": ["brightness"],
    "brightness_up": ["brightness up", "brighter", "turn the brightness up", "turn up the brightness"],
    "brightness_down": ["brightness down", "dimmer", "dim the screen", "turn the brightness down",
                        "turn down the brightness"],
    # "battery" reads; these three change something (power-profiles-daemon's own three).
    "battery": ["battery"],
    # The quick settings card above the pill (shell/SettingsCard.qml): wifi, sound, brightness and battery open it too,
    # at their own part.
    "settings": ["settings", "quick settings"],
    "display": ["display", "display settings", "screen settings"],
    "power_settings": ["power", "power settings", "sleep settings"],
    "power_saver": ["power saver", "power saver on", "turn on power saver", "save battery", "save power"],
    "power_balanced": ["balanced", "balanced power", "power saver off", "turn off power saver"],
    "power_full": ["full power", "performance", "high performance"],
    # The account's password: what the lock screen asks for.
    "password": ["set a password", "set my password", "set password", "change my password", "change password",
                 "change the password"],
    "remote": ["remote", "remote control", "start remote control", "remote session", "start a remote session"],
    "remotestatus": ["remote status", "remote control status"],
    "remotestop": ["remote stop", "stop remote", "stop remote control", "remote off"],
    "install": ["install", "install bombadil", "install on this computer", "install to disk", "install this"],
    "voice": ["voice"],   # agentd opens the name and voice card itself
    CALENDAR: ["calendar"],   # the day's card, as "today" is
    # Which Bombadil this is, read from two small files with no model (version.py). It is typed, not completed.
    "version": ["version", "what version is this", "what version", "which version"],
}
# "update" runs the update as a turn, so it has the live line and Undo; "updates" shows what is waiting, with no
# model and nothing changed. Words, not sentences: "update the system" and "update?" are for the agent.
UPDATE_WORDS = {"update": ["update", "update now", "update everything", "update all"],
                "updates": ["updates", "check for updates", "check updates", "show updates", "any updates"]}
# The Mail window (a kit app that ships with Bombadil), and what people call it.
MAIL_APP = "mail"
MAIL_WORDS = {"mail": ["mail", "email", "e-mail", "inbox", "my mail", "my email", "my inbox"]}
MAIL_SHOW_SECONDS = 1.0   # the service is asked to show a view and never waited for longer than this
# Typed alone while a draft waits, these are not for the model: sending is the person's press. The
# words themselves, with the little words people put before and after them ("ok send it now").
SEND_WORDS = ("send", "send it", "send that", "send this")
SEND_BEFORE = ("yes", "yeah", "ok", "okay", "please", "go ahead and")
SEND_AFTER = ("now", "please")
SEND_LINE = "Sending is yours. It's under the pointer."
MAIL_SHADOWED = "an app of yours called mail stands in front of Mail; rename it to open Mail"
# Messages and connections (docs/CONNECT.md). The words that open the unread messages and "Connected here", and the
# ones that start connecting a service. They are matched before the person's own apps, as Mail's are, so that each
# always means the same thing; none is the name of a built-in app, so apps.RESERVED has nothing to add for them.
CONNECT_VIEWS = {"unread": ["slack", "messages", "unread", "what did i miss", "what did i miss on slack"],
                 "connected": ["connections", "connected", "whats connected", "what is connected"],
                 "today": ["today", "my day", "my calendar", "whats on today", "what is on today",
                           "what do i have today"]}
CONNECT_TITLES = {"unread": "your unread messages", "connected": "Connected here", "today": "today"}
CONNECT_VERB = "connect"
CONNECT_ENTRIES = {"messages": "Messages", "connections": "Connections", "today": "Today"}   # what Tab offers, by name
# "connect calendar" asks which; naming one starts on its page.
CALENDAR_WORDS = {"": ["calendar", "my calendar", "a calendar"],
                  "google": ["google calendar", "my google calendar"],
                  "outlook": ["outlook", "outlook calendar", "my outlook calendar"]}
# An app of yours named like one of these words cannot be opened from the pill any more, so Tab does not offer it.
CONNECT_CLAIMED = frozenset(w for words in CONNECT_VIEWS.values() for w in words)
# Pictures of the machine, drawn from the machine (sysmap) with no model: whole questions people
# ask about it, each exactly (after lowercasing, without punctuation and the article). Anything
# longer or different goes to the agent, which has system_map for the same pictures.
PICTURE_PHRASES = {
    "network": ["how am i connected", "am i connected", "am i online", "how is my internet connected",
                "network map", "connection map"],
    "boot": ["what starts when i boot", "what starts at boot", "what starts on boot", "what runs at boot",
             "what runs when i boot", "boot map"],
    "disks": ["where did my disk go", "where did my space go", "where did my disk space go", "my disks",
              "disk map", "what disks do i have"],
    "sound": ["what's playing where", "whats playing where", "what is playing where", "sound map",
              "where is my sound going"],
    "screens": ["my screens", "my monitors", "screen map", "what screens do i have"],
    "computer": ["this computer", "my computer", "about this computer", "about my computer",
                 "what works on this computer", "what works here", "what doesn't work on this computer",
                 "what doesnt work on this computer", "does everything work here",
                 "does everything work on this computer", "will this computer work",
                 "what is in this computer", "what's in this computer", "whats in this computer",
                 "what hardware do i have", "do i need drivers", "do i need a driver"],
}
PICTURE_TITLES = {"network": "how you're connected", "boot": "what starts when you boot", "disks": "your disks",
                  "sound": "what's playing where", "screens": "your screens", "computer": "this computer"}
# "will my wifi work if i install", "does the camera work here": the same picture, asked about one part of the
# computer (a hardware.KEYS). The part has to be one of these words, so "does my code work" is for the agent.
PART_WORDS = {
    "graphics": ["graphics", "graphics card", "graphics chip", "nvidia card", "gpu"],
    "wifi": ["wifi", "wi-fi", "wi fi"],
    "bluetooth": ["bluetooth"],
    "sound": ["sound", "speakers"],
    "brightness": ["brightness", "screen brightness"],
    "touchpad": ["touchpad", "trackpad"],
    "battery": ["battery"],
    "wired": ["wired network", "network port", "ethernet"],
    "camera": ["camera", "webcam"],
    "fingerprint": ["fingerprint reader", "fingerprint sensor"],
}
# People call it by what it is. Only in the words above: "my laptop" is no name for anything else here.
_COMPUTER_RE = re.compile(r"\b(?:laptop|pc)\b")
_PART_RE = re.compile(r"^(?:will|do|does) (?:my |the |its )?([a-z -]{3,20}?) work(?: (?:here|on this computer|"
                      r"(?:if|when|once|after) i install(?: it| this| bombadil)?|once installed|after installing))?$")
# A question a widget answers with itself, the same as "show machine" (same rules as the pictures:
# the whole sentence, exactly). The machine card then stays up for 30 seconds (vitals.ASK_FOR).
WIDGET_QUESTIONS = {
    "machine": ["how's the machine", "how is the machine", "how's the machine doing", "how is the machine doing",
                "how's my machine", "how is my machine", "how's my computer", "how is my computer",
                "how's my computer doing", "how is my computer doing", "hows the machine", "hows my computer"],
}
# (Matched on the text as typed: unit names have capitals, NetworkManager.service.)
_NEEDS_RE = re.compile(r"^what does (?:the )?([a-z0-9@._+-]{1,60}?)(?: service)? (?:need|depend on|require)$", re.I | re.A)
# Only while a turn runs: the reason for the step in front of you, answered from what the agent
# said just before it, with no model. At any other time "why" is a question for the agent.
WHY_WORDS = {"why"}
OPEN_VERBS = ("open", "show", "launch", "start", "run", "bring up", "go to", "switch to")
CLOSE_VERBS = ("close", "quit", "exit", "kill")
HIDE_VERBS = ("hide", "put away")
# A widget takes only the verbs that mean a thing on the screen: "start now" and "run now" are
# sentences for the agent, not the desk. "keep" is the one more: it stays on the desk at rest ("keep machine",
# "keep machine on the desk"), and is read only of a widget that has a face to keep.
WIDGET_VERBS = ((("open", "show", "bring up"), "open"), (("close",), "close"), (("hide", "put away"), "hide"),
                (("keep",), "keep"))
KEEP_TAILS = (" on the desk", " on my desk")
# A widget whose name is also the Tips app's command ("tips" is both): its open words are the app's, so "tips",
# "show tips" and "open tips" open the app (TIPS_COMMANDS, the one table of them) and the desk never answers an open
# verb for it. Only "hide tips", "put tips away" and "keep tips" are desk words. Saying "tips" never brings a card
# that was put away back: the card comes back by "keep tips" (or a press on the Widgets card).
APP_WIDGETS = {w for w in WIDGETS if w in TIPS_COMMANDS}
# Not offered as completions: Tab should never land on these by accident, and a question
# is typed rather than completed.
NO_COMPLETE = {"restart", "shutdown", "lock", "sleep", "stop", "closechat", "wifi_on", "bluetooth_on", "volume_up",
               "volume_down",
               "mute", "unmute", "newkey",
               "brightness_up", "brightness_down", "power_saver", "power_balanced", "power_full", "password",
               "why", "whyhere", "version", "remotestop", CALENDAR}
# Words that change something about the computer, or put it away: with a question mark they ask, and the agent answers.
NOT_ASKED = {"restart", "shutdown", "sleep", "lock", "desk", "widgets", "chat", "closechat", "wifi_on",
             "bluetooth_on", "brightness_up", "remotestop",
             "brightness_down", "power_saver", "power_balanced", "power_full", "password", "newkey"}
# What switches a radio on: the part (hardware.KEYS), its name in rfkill, and the command, which whoever sits at the
# computer may run without a password. (NetworkManager remembers that the Wi-Fi was off, so it is the one to ask.)
RADIO_ON = {"wifi_on": ("wifi", "wlan", ["nmcli", "radio", "wifi", "on"]),
            "bluetooth_on": ("bluetooth", "bluetooth", ["rfkill", "unblock", "bluetooth"])}
RADIO_WAIT = 4.0    # seconds: on some laptops the chip is unplugged while it is off, and has to be found again
VOLUME_STEP = "5%"
BRIGHTNESS_STEP = "5%"
# What each power word sets, and what the setting is called when it is read back.
POWER_PROFILES = {"power_saver": "power-saver", "power_balanced": "balanced", "power_full": "performance"}
POWER_TITLES = {"power-saver": "power saver", "balanced": "balanced", "performance": "full power"}
DISK_PASSWORD = "The disk keeps its own password, the one you type when the computer starts."
# Typing a password twice goes wrong easily, and passwd leaves after one try, taking the drawer with it.
_PASSWD = r"""
printf '%s\n\n' "$1"
for try in 1 2 3; do
    if passwd; then
        printf '\n%s\n' "$2"
        break
    fi
    echo
done
printf '\nPress Enter to close this.'
read -r _
"""

DETAILS_CLASS = "bombadil-details"
# How the word "install" runs the installer in the drawer: a drawer started with this is the installer's, and is not
# closed while it runs (close_details).
INSTALL_ARGV = ["sudo", "bombadil-install"]
# Said when the drawer is put away over an install, and when a word would end one (agentd).
INSTALL_GOES_ON = "The installer is still open. Type install to see it again."
STILL_INSTALLING = "Bombadil is still being installed. Try this when it has finished."
# The widget's name. Not a command table entry: an app of the person's own called Noticed must win, and the
# loop service (not the launcher) does what it says.
NOTICED = "noticed"
BRAIN_APP = "brain"
TIPS_APP = "tips"


@dataclass
class Action:
    kind: str          # "panel", "app", "widget", "session", "project", "noticed", or a command name ("undo", "stop", ...)
    target: str = ""   # panel, app or widget name; a session's key; a project's folder name; for "noticed" the same as verb
    verb: str = "open"  # open, close, hide; "start" for `claude <project> [role]`
    title: str = ""    # what the line calls it: "the browser", "Passwords", "reviewer on Bombadil"
    tool: str = ""     # coding sessions: claude, codex or shell
    role: str = ""
    word: str = ""     # the words.toml phrase that matched, when one did
    point: int = 0     # "undo" from a button: the restore point its line was about, 0 for the word


# Coding sessions: `claude|codex|shell <project> [role]`, a project's or a session's name,
# "end <name>" and "what's running?". Checked before app names: project, then session, then app, and
# after Bombadil's own words (a model, the brain, Mail, a panel), which no project or session shadows.
DEV_RE = re.compile(r"(claude|codex|shell) ([^\s]+)(?: ([^\s]+))?")
SESSIONS_WORDS = {"sessions", "coding sessions", "list sessions"}
END_VERBS = ("end",)

# The "running" card (running.py): every window and every program with no window, with a button to close or stop it.
RUNNING_WORDS = {"running": ["running", "whats running", "what is running", "programs", "running programs",
                             "show programs", "show running programs", "background programs", "task manager",
                             "whats open", "what is open", "whats running in the background",
                             "what is running in the background"]}
# "close terminals" closes the idle ones, "close terminal 2" that one, "close window" the one in front. They are
# the person's words: a turn's process is refused them (agentd).
TERMINALS_WORDS = ("terminals", "all terminals", "all the terminals", "all my terminals", "my terminals",
                   "every terminal", "idle terminals", "idle terminal windows", "terminal windows")
WINDOW_WORDS = ("window", "this window", "that window", "the window")
CLOSING = ("terminals", "window")      # the action kinds above


def _live() -> bool:
    """True on the USB stick, false on an installed computer."""
    return Path("/run/archiso").exists()


def _drawers(table: dict) -> list[int]:
    """The drawer's terminals that run now."""
    return [p.pid for p in table.values() if f"--app-id={DETAILS_CLASS}" in p.cmdline.split("\0")]


def _installer_drawers(drawers: list[int], table: dict) -> set[int]:
    """Those of the drawers that are the installer's: started for it (the script may not have begun yet), or with
    bombadil-install running in them."""
    out = set()
    for pid in drawers:
        argv = [a for a in table[pid].cmdline.split("\0") if a]
        under = {c: table[c] for c in procs.descendants(pid, table) if c in table}
        if argv[-len(INSTALL_ARGV):] == INSTALL_ARGV or procs.system_installers(under):
            out.add(pid)
    return out


def normalize(text: str, keep_case: bool = False) -> str:
    t = " ".join(str(text).split())
    return (t if keep_case else t.lower()).strip(" .!?,;:")


def _key(s: str) -> str:
    """'Wi-Fi' -> 'wifi'. Only spaces, hyphens and underscores fold away: any other letter or
    sign ('почему wifi', '¿restart') makes the text no launcher word at all."""
    k = re.sub(r"[\s_-]+", "", str(s).lower())
    return k if re.fullmatch(r"[a-z0-9]+", k) else ""


def _title_key(s: str) -> str:
    return " ".join(str(s).split()).casefold()


def _strip_verb(t: str, verbs) -> str | None:
    for v in verbs:
        if t.startswith(v + " "):
            rest = t[len(v) + 1:]
            return rest[4:] if rest.startswith("the ") else rest
    return None


def _lookup(word: str, table: dict[str, list[str]]) -> str | None:
    k = _key(word)
    if not k:
        return None
    for name, words in table.items():
        if any(_key(w) == k for w in words):
            return name
    return None


def _own_chat(t: str, app_list: list, dev_names, use_words: bool) -> "Action | None":
    """An app, project or word of the person's own that is called what the reading panel's word is: it wins, since it
    would have no other way to be opened, or closed, by its name."""
    for verbs, verb in ((OPEN_VERBS, "open"), (CLOSE_VERBS, "close"), (HIDE_VERBS, "hide"), ((), "open")):
        name = _strip_verb(t, verbs) if verbs else t.removeprefix("the ")
        app = None if name is None else _find_app(name, app_list)
        if app is not None:
            return Action("app", app.name, verb, app.title)
    if dev_names is not None and (found := _dev_match(t, dev_names)) is not None:
        return found
    return _word_action(t, app_list) if use_words else None


def _find_app(word: str, app_list: list) -> "apps.App | None":
    k, title = _key(word), _title_key(word)
    if not k and not title:
        return None
    for a in app_list:
        if (k and k in (_key(a.name), _key(a.title))) or title == _title_key(a.title):
            return a
    return None


def known_apps() -> list:
    """The apps, skipping what is not one: a copy named passwords.bak, a folder with no
    main.qml. An app.toml that does not parse still lists the app under its folder name."""
    root = paths.apps_dir()
    try:
        dirs = sorted(root.iterdir()) if root.is_dir() else []
    except OSError:
        return []
    out = []
    for d in dirs:
        try:
            if not apps.NAME_RE.match(d.name) or not (d / "main.qml").exists():
                continue
            out.append(apps.load(d.name))
        except Exception:  # noqa: BLE001 - one broken app never hides the others
            out.append(apps.App(d.name, d, d.name))
    return out


def _dev_match(t: str, d) -> Action | None:
    """Coding sessions by name. `t` is normalized ASCII text."""
    m = DEV_RE.fullmatch(t)
    if m:
        folder = d.project(m.group(2))
        if folder is None:
            return None   # "claude what is this" is for the agent
        role = m.group(3) or m.group(1)
        return Action("session", folder.name, "start", f"{role} on {dev.project_title(folder.name)}",
                      tool=m.group(1), role=role)
    if t.replace("'", "") in SESSIONS_WORDS:
        return Action("sessions")
    ending = _strip_verb(t, END_VERBS)
    word = ending if ending is not None else (_strip_verb(t, OPEN_VERBS) or t)
    if ending is not None:
        found = _dev_end(ending, d)
        if found is not None:
            return found
    else:
        folder = d.project(word)
        if folder is not None:
            return Action("project", folder.name, "open", dev.project_title(folder.name))
    # "reviewer", "reviewer bombadil", "reviewer on bombadil"; "end reviewer"
    parts = word.split()
    if len(parts) == 3 and parts[1] == "on":
        parts = [parts[0], parts[2]]
    if not parts or len(parts) > 2:
        return None
    found = d.named(parts[0])
    if len(parts) == 2:
        folder = d.project(parts[1])
        found = [s for s in found if folder is not None and dev.key(s.project) == dev.key(folder.name)]
    if len(found) > 1:
        where = " and ".join(dev.project_title(s.project) for s in found)
        return Action("choose", parts[0], "end" if ending is not None else "open", f"{parts[0]} is on {where}",
                      role=found[0].project.lower())
    if found:
        s = found[0]
        if ending is not None:
            return Action("end", s.key, "end", s.title, tool=s.tool, role=s.role)
        return Action("session", s.key, "open", s.title, tool=s.tool, role=s.role)
    return None


def _dev_end(word: str, d) -> Action | None:
    """"end claude myapp" and "end myapp": the sessions a role cannot name. A project
    with one session ends it; with several, say which."""
    m = DEV_RE.fullmatch(word)
    folder = d.project(m.group(2)) if m else d.project(word)
    if folder is None:
        return None
    title = dev.project_title(folder.name)
    if m:
        role = m.group(3) or m.group(1)
        k = f"{dev.slug(folder.name)}/{role}"
        s = d.sessions.get(k)
        if s is None or s.state == "ended":
            return Action("end", "", "end", f"{role} on {title}", role=role)
        return Action("end", s.key, "end", s.title, tool=s.tool, role=s.role)
    found = [s for s in d.on_project(folder) if not s.yours]
    if len(found) == 1:
        s = found[0]
        return Action("end", s.key, "end", s.title, tool=s.tool, role=s.role)
    if not found:
        return Action("end", "", "end", title)
    roles = [s.role for s in found]
    listed = ", ".join(roles[:-1]) + " and " + roles[-1]
    return Action("choose", roles[0], "end", f"{title} runs {listed}", role=folder.name.lower())


def _picture(t: str, typed: str = "") -> Action | None:
    """"how am i connected" -> the network picture; "what does bluetooth need" -> that service's.
    `t` is the lowercased text, `typed` the same with the capitals it came with."""
    for kind, phrases in PICTURE_PHRASES.items():
        if t in phrases:
            return Action("picture", kind, "open", PICTURE_TITLES[kind])
    here = _COMPUTER_RE.sub("computer", t)
    if here in PICTURE_PHRASES["computer"]:
        return Action("picture", "computer", "open", PICTURE_TITLES["computer"])
    m = _PART_RE.match(here)
    part = _lookup(m.group(1), PART_WORDS) if m else None
    if part:
        return Action("picture", f"computer:{part}", "open", PICTURE_TITLES["computer"])
    m = _NEEDS_RE.match(typed or t)
    unit = sysmap.find_unit(m.group(1)) if m else None
    if unit:
        name = unit.removesuffix(".service")    # as the machine spells it: NetworkManager
        return Action("picture", f"service:{name}", "open", f"what {name} needs")
    return None


def _close_action(word: str) -> Action | None:
    """What "close <word>" closes when the word is no app or panel: terminals, one by number, the window."""
    if word in TERMINALS_WORDS:
        return Action("terminals", "all", "close", "the terminals")
    numbered = re.fullmatch(r"(?:terminal|console) (?:number )?#?(\d{1,2})", word)
    if numbered:
        return Action("terminals", numbered[1], "close", f"Terminal {numbered[1]}")
    if word in WINDOW_WORDS:
        return Action("window", "front", "close", "the window")
    return None


def _fixed_word(t: str) -> bool:
    """Is this text one of Bombadil's own words: a model, the brain's, Tips, Mail, Autopilot, what it holds, what it
    knows, Noticed, messages, the day, a panel, remote control? A project or a session named like one never stands in
    for it ("open mail" opens Mail whatever ~/Projects holds); its own form, "claude mail", still names the project."""
    if any(_lookup(t, table) is not None for table in (COMMANDS_WORDS,
                                                       MODEL_WORDS, EFFORT_WORDS, MODEL_CARD_WORDS, BRAIN_COMMANDS,
                                                       TIPS_COMMANDS, AUTOPILOT_COMMANDS, HOLDING_COMMANDS,
                                                       MEMORY_COMMANDS)) \
            or _lookup(t.replace("'", ""), RUNNING_WORDS) is not None:
        return True
    for verbs in (OPEN_VERBS, CLOSE_VERBS, HIDE_VERBS, ()):
        word = _strip_verb(t, verbs) if verbs else t.removeprefix("the ")
        if word is not None and (word == NOTICED or any(_lookup(word, table) is not None for table in (
                MAIL_WORDS, PANEL_WORDS, CONNECT_VIEWS))):
            return True
        # The calendar is the day too. Remote control works in ~/Projects/remote (remote.default_folder), which
        # it makes itself: that folder must not take the word that started it.
        if word is not None and _lookup(word, UTILITY_COMMANDS) in (CALENDAR, "remote", "remotestatus", "remotestop"):
            return True
    return False


def _kept_action(t: str, kept, app_list: list, dev_names) -> Action | None:
    """"stop watching new PDFs", "pause iso download" -> that promise or watcher, by its whole name. `kept` is
    (name, title) of everything in the list (autopilot.Autopilot.names), or what gives them: asking systemd takes a
    moment, so only when one of these verbs was typed. Two with one title are for the agent
    to ask about, and so is "stop" with what is an app's, a project's or a session's name as well."""
    for verbs, verb, sure in KEPT_VERBS:
        word = _strip_verb(t, verbs)
        if not word:
            continue
        if verb == "run":
            word = word.removesuffix(" now")
        key = _title_key(word)       # without its "the", so a title loses its own too
        kept = kept() if callable(kept) else kept
        found = {name: title for name, title in reversed(kept)
                 if key in (_title_key(normalize(title)).removeprefix("the "), name)}
        found = list(found.items())
        if len(found) != 1 or (found[0][0].startswith("job:") and (sure or verb != "stop")) \
                or (verb == "run" and not found[0][0].startswith("routine-")):
            return None
        if not sure and (_find_app(word, app_list) is not None
                         or (dev_names is not None and (dev_names.project(word) or dev_names.named(word)))):
            return None
        return Action("kept", found[0][0], verb, found[0][1])
    return None


def match(text: str, app_list: list | None = None, dev_names=None, busy: bool = False, kept=(), *,
          use_words: bool = True) -> Action | None:
    """The local action for exactly this text, or None to send it to the agent. `dev_names`
    (agentd's dev.Dev) adds the coding sessions' words. `busy`: a turn is running, so a bare "why"
    asks about its current step. `kept`: the promises and watchers, for "stop" and a name.
    `use_words=False` leaves words.toml out: it is how `means` asks what a phrase already does."""
    raw = str(text).strip()
    if not raw or raw.startswith("!"):
        return None   # "!cmd" is a shell command, whatever follows the "!"
    noted = notes.body(raw)
    if noted:
        return Action("note", noted, "add", "your notes")     # written to ~/Notes (notes.py), with no model
    if raw == "?":
        return Action("commands", title=COMMANDS_TITLE)
    t = normalize(raw)
    if not t:
        return None
    app_list = known_apps() if app_list is None else app_list
    if t.startswith("bombadil ") and (spelled := TERMINAL_SPELLINGS.get(t.removeprefix("bombadil "))) is not None \
            and (spelled in TERMINAL_ASKED or not raw.endswith("?")):
        return match(spelled, app_list, dev_names, busy, kept, use_words=use_words)
    # A sentence in another script or with signs in it is for the agent, even when one
    # launcher word is in it; only an app's own title (Café, Recipes 🍲) opens here.
    plain = t.isascii()
    if busy and plain and t in WHY_WORDS:
        return Action("why")
    apostrophe = t.replace("’", "'")   # "what’s playing where", typed on a phone
    picture = _picture(apostrophe, normalize(raw, keep_case=True)) if apostrophe.isascii() else None
    if picture is not None and _find_app(t, app_list) is None:
        return picture
    for widget, questions in WIDGET_QUESTIONS.items():
        if apostrophe in questions and _find_app(t, app_list) is None:
            return Action("widget", widget, "open", WIDGET_TITLES[widget])
    if plain and _key(t) in {_key(w) for w in SIGNIN_WORDS}:
        return Action("signin")
    if plain:
        for verbs in (PROVIDER_VERBS,):
            word = _strip_verb(t, verbs)
            name = _lookup(word, PROVIDER_WORDS) if word else None
            if name:
                return Action("provider", name, title=name.capitalize())
    if plain:
        for verb in REST_VERBS:
            word = _strip_verb(t, (verb,))
            target = _lookup(word, REST_TARGETS) if word else None
            if target:
                return Action("rest", target, verb, REST_TITLES[target])
    cmd = _lookup(t, CORE_COMMANDS) if plain else None
    if not cmd and kept and not raw.endswith("?") \
            and (mine := _kept_action(t, kept, app_list, dev_names)) is not None:
        return mine      # after "stop" and the machine's own words, before anything an app or a project is called
    if cmd:
        if cmd in NOT_ASKED and raw.endswith("?"):
            return None   # "restart?" asks, it does not tell
        if cmd in ("chat", "closechat") and (own := _own_chat(t, app_list, dev_names, use_words)) is not None:
            return own
        return Action(cmd)
    bare = apostrophe.replace("'", "")
    if bare.isascii() and _lookup(bare, RUNNING_WORDS) and _find_app(t, app_list) is None:
        return Action("running", title="what is running")
    if plain and _lookup(t, COMMANDS_WORDS) and _find_app(t, app_list) is None:
        return Action("commands", title=COMMANDS_TITLE)
    if dev_names is not None and plain and not _fixed_word(t):
        found = _dev_match(t, dev_names)
        if found is not None:
            return found
    update = _lookup(t, UPDATE_WORDS) if plain else None
    if update and not (update == "update" and raw.endswith("?")) and _find_app(t, app_list) is None:
        return Action(update, title="Updates")
    model = _lookup(t, MODEL_WORDS) if plain else None
    if model:
        return Action("model", model, title=MODEL_TITLES[model])
    effort = _lookup(t, EFFORT_WORDS) if plain else None
    if effort:
        return Action("effort", effort, title=models.EFFORT_TITLES[effort])
    if plain and _lookup(t, MODEL_CARD_WORDS) and _find_app(t, app_list) is None:
        return Action("modelcard", title="Model and effort")
    brain = _lookup(t, BRAIN_COMMANDS) if plain else None
    if brain:
        return Action(brain)
    tips = _lookup(t, TIPS_COMMANDS) if plain else None
    if tips:
        return Action(tips, title="Tips")
    # An app of yours called Reminders opens for "reminders"; only the list's own name is always the list.
    hold = _lookup(t, HOLD_WORDS) if plain else None
    if hold:
        return Action("hold", verb=hold, title="everything")
    if plain and _lookup(t, AUTOPILOT_COMMANDS) and (_key(t) in AUTOPILOT_CLAIMED or _find_app(t, app_list) is None):
        return Action("autopilot", title="Autopilot")
    if plain and _lookup(t, HOLDING_COMMANDS):
        return Action("holding", title="what I am holding")
    if plain and _lookup(t, MEMORY_COMMANDS):
        return Action("memory", title="what I know about you")
    connect = _connect_action(apostrophe) if apostrophe.isascii() else None
    if connect is not None and not (connect.target == "today" and _own_day(t, app_list)):
        return connect
    for verbs, verb in ((OPEN_VERBS, "open"), (CLOSE_VERBS, "close"), (HIDE_VERBS, "hide"), ((), "open")):
        word = _strip_verb(t, verbs) if verbs else (t[4:] if t.startswith("the ") else t)
        if word is None:
            continue
        if plain and _lookup(word, MAIL_WORDS) is not None:
            # Before the person's own apps, unlike every other word: the window that opens for "mail" is the
            # one whose Send is a press, so an app that is called Mail (or Inbox) must not stand in for it.
            return Action("mail", MAIL_APP, verb, "Mail")
        app = _find_app(word, app_list)
        if app is not None:
            return Action("app", app.name, verb, app.title)
        if not plain:
            continue
        panel = _lookup(word, PANEL_WORDS)
        if panel is not None:
            if (panel, verb) == ("terminal", "close") and raw.endswith("?"):
                return None   # "close terminal?" asks, it does not tell: closing has no undo
            return Action("panel", panel, verb, PANEL_TITLES[panel])
        if verb == "close" and (closing := _close_action(word)) is not None:
            return None if raw.endswith("?") else closing
        if verb == "open":
            util = _lookup(word, UTILITY_COMMANDS)
            if util in NOT_ASKED and (raw.endswith("?") or t.startswith(("show ", "open "))):
                return None   # "balanced?" asks too, and "show performance" wants to see something
            if util and (verbs or word == t):
                # "calendar" alone is the day too, unless an app of yours has that name.
                return Action("messages", "today", "open", CONNECT_TITLES["today"]) if util == CALENDAR else Action(util)
        if verb == "open" and word == notes.WORD:
            # After the app lookup above, so an app called Note keeps its name.
            return Action("note", "", "open", "your notes")
        if verb != "close" and word == NOTICED:
            # After the app lookup above, so an app called Noticed keeps its name. The verb is
            # in target too: the loop service reads whichever it likes.
            return Action("noticed", verb, verb, "Noticed")
    widget = _widget_action(t, app_list) if plain and not raw.endswith("?") else None
    if widget is not None:
        return widget
    # Projects, sessions and aliases go above this line, never below it.
    return _word_action(t, app_list) if use_words else None


def _own_day(t: str, app_list: list) -> bool:
    """Whether "my day" or "open my calendar" names an app of the person's. A planner is a thing people make, and it
    opens by its name. "today" is the card's alone: no app can be called that (apps.CLAIMED)."""
    words = [_strip_verb(t, OPEN_VERBS), t.removeprefix("the ")]
    return any(word and _key(word) != "today" and _find_app(word, app_list) is not None for word in words)


def _connect_action(t: str) -> Action | None:
    """"slack", "show messages", "what's connected" -> the card that opens; "connect linear" -> the setup of that
    service. Exactly these words: "connect to wifi" or "connect slack to the launch channel" are for the agent.
    `t` is the lowercased text, apostrophes as they came."""
    t = t.replace("'", "")
    service = t[len(CONNECT_VERB) + 1:] if t.startswith(CONNECT_VERB + " ") else None
    if service in SERVICES:
        return Action("connect", service, "open", SERVICE_TITLES.get(service, service.capitalize()))
    if service is not None:
        for provider, words in CALENDAR_WORDS.items():
            if service in words:
                return Action("connect", CALENDAR, "open", "your calendar", tool=provider)
    for verbs in (OPEN_VERBS, ()):
        word = _strip_verb(t, verbs) if verbs else t.removeprefix("the ")
        view = _lookup(word, CONNECT_VIEWS) if word else None
        if view is not None:
            return Action("messages", view, "open", CONNECT_TITLES[view])
    return None


def is_send_word(text: str) -> bool:
    """Is this only "send" (send it, yes send, ...)? Whether it is answered here depends on whether a
    draft waits, which only agentd can tell; a question ("send it?") is left to the agent, like
    "restart?"."""
    raw = str(text).strip()
    t = normalize(raw).replace(",", "")
    if not t.isascii() or raw.endswith("?") or raw.startswith("!"):
        return False
    for _ in range(4):   # as many little words as anyone puts there
        before = next((w for w in SEND_BEFORE if t.startswith(w + " ")), None)
        after = next((w for w in SEND_AFTER if t.endswith(" " + w)), None)
        if before is None and after is None:
            break
        t = t[len(before) + 1:] if before else t[:-len(after) - 1]
    return t in SEND_WORDS


def _widget_action(t: str, app_list: list) -> Action | None:
    """"show machine", "hide the now", "put watching away". Apps and panels have been tried by
    now, so an app you named Now still opens with its own name."""
    for verbs, verb in WIDGET_VERBS:
        word = _strip_verb(t, verbs)
        if word is not None and verb == "keep":
            # "keep machine on the desk": the tail says where, which the verb already means. Only the widgets
            # on the Widgets card: "keep away" and "keep alive" are sentences for the agent.
            word = next((word[:-len(tail)] for tail in KEEP_TAILS if word.endswith(tail)), word)
            widget = _lookup(word, {w: WIDGET_WORDS[w] for w in WIDGET_WORDS if WIDGETS[w].listed})
        else:
            widget = _lookup(word, WIDGET_WORDS) if word is not None else None
        if widget is not None and not (verb == "open" and widget in APP_WIDGETS):
            return Action("widget", widget, verb, WIDGET_TITLES[widget])
    if t.startswith("put ") and t.endswith(" away"):
        word = t[4:-5].removeprefix("the ")
        widget = _lookup(word, WIDGET_WORDS)
        if widget is not None and _find_app(word, app_list) is None:
            return Action("widget", widget, "hide", WIDGET_TITLES[widget])
    return None


def _word_action(t: str, app_list: list) -> Action | None:
    """A word they made: the whole text, or the text after an opening verb, as an app's name can
    be. Tried last, so a word never shadows anything; one put away, or whose app is gone,
    matches nothing and the text goes to the agent."""
    for phrase in [t] + [t[len(v) + 1:] for v in OPEN_VERBS if t.startswith(v + " ")]:
        w = wordbook.lookup(phrase)
        if w is None:
            continue
        if w.kind == "panel":
            if w.name in PANEL_TITLES:
                return Action("panel", w.name, "open", PANEL_TITLES[w.name], word=w.phrase)
        else:
            app = next((a for a in app_list if a.name == w.name), None)
            if app is not None:
                return Action("app", app.name, "open", app.title, word=w.phrase)
    return None


def means(text: str, app_list: list | None = None, dev_names=None) -> str:
    """What this text already does without a word of theirs: "an app", "a panel", "a coding session",
    "a command", "a utility word", or "" when it is free. words.add asks this before it makes a word."""
    a = match(text, app_list, dev_names, use_words=False)
    if a is None:
        return ""
    if a.kind in ("session", "project", "sessions", "end", "choose"):
        return "a coding session"
    if a.kind in ("app", "panel"):
        return {"app": "an app", "panel": "a panel"}[a.kind]
    return "a utility word" if a.kind in UTILITY_COMMANDS else "a command"


def entries(app_list: list | None = None, dev_names=None) -> list[dict]:
    """What the pill can complete with Tab: apps first, then projects and sessions, then panels,
    widgets, then commands."""
    app_list = known_apps() if app_list is None else app_list
    out = [{"name": a.name, "title": str(a.title), "kind": "app", "words": [str(a.title).lower(), a.name]}
           for a in app_list
           if a.name != MAIL_APP and a.name not in CONNECT_CLAIMED | AUTOPILOT_CLAIMED | HOLDING_CLAIMED]
    out.append({"name": MAIL_APP, "title": "Mail", "kind": "app", "words": list(MAIL_WORDS["mail"])})
    # Enter on one of Bombadil's own words does Bombadil's thing (_fixed_word), so the pill must not hint or complete
    # a project or a session by that word. A project has no other name here; a session keeps its title.
    for entry in dev_names.names() if dev_names is not None else []:
        if entry["words"] and _fixed_word(normalize(entry["words"][0])):
            if entry["kind"] == "project":
                continue
            entry = {**entry, "words": []}
        out.append(entry)
    out += [{"name": p, "title": PANEL_TITLES[p].removeprefix("the ").capitalize() if p != "files" else "Files",
             "kind": "panel", "words": words} for p, words in PANEL_WORDS.items()]
    # `keep`: the ones "keep ..." is a launcher word of (the widgets on the Widgets card; "keep watching" is answered
    # here, and says when Watching shows), so the pill can hint and complete it as it does "show machine".
    for w, words in WIDGET_WORDS.items():
        entry = {"name": w, "title": WIDGET_TITLES[w], "kind": "widget", "words": words, "keep": WIDGETS[w].listed}
        # "show tips" and "open tips" are the Tips app's words, not the desk's. Should nothing answer them, the pill
        # must not hint or complete them as it does "show machine", so the entry says so; while the app answers
        # them (TIPS_COMMANDS) the flag is absent and the hint is true.
        if w in APP_WIDGETS and match(f"show {words[0]}", []) is None:
            entry["open"] = False
        out.append(entry)
    for table in (CORE_COMMANDS, UPDATE_WORDS, BRAIN_COMMANDS, TIPS_COMMANDS, AUTOPILOT_COMMANDS, HOLDING_COMMANDS,
                  MEMORY_COMMANDS, UTILITY_COMMANDS):
        out += [{"name": c, "title": words[0].capitalize(), "kind": "command", "words": words[:1]}
                for c, words in table.items()
                if c not in NO_COMPLETE and not (c == "chat" and _find_app(c, app_list) is not None)]
    out.append({"name": "signin", "title": "Sign in", "kind": "command", "words": ["sign in"]})
    if _find_app("running", app_list) is None:
        out.append({"name": "running", "title": "Running", "kind": "command", "words": ["running"]})
    out += [{"name": f"model:{m}", "title": f"Use {title}", "kind": "command", "words": [f"use {m}"]}
            for m, title in MODEL_TITLES.items()]
    out += [{"name": f"effort:{e}", "title": f"{title} effort", "kind": "command", "words": [f"effort {e}"]}
            for e, title in models.EFFORT_TITLES.items()]
    if _find_app("model", app_list) is None:
        out.append({"name": "modelcard", "title": "Model and effort", "kind": "command", "words": ["model"]})
    out += [{"name": name, "title": title, "kind": "command", "words": [name]}
            for name, title in CONNECT_ENTRIES.items()]
    if _find_app("commands", app_list) is None:
        out.append({"name": "commands", "title": COMMANDS_TITLE, "kind": "command", "words": ["commands"],
                    "also": COMMANDS_WORDS["commands"][1:]})
    if _find_app(NOTICED, app_list) is None:   # an app called Noticed is listed above already
        out.append({"name": NOTICED, "title": "Noticed", "kind": "command", "words": [NOTICED]})
    # "bombadil remote" runs as "remote" does, so the hint beside the field says so; Tab never completes to it.
    for typed, word in TERMINAL_SPELLINGS.items():
        for e in out:
            if word in e["words"] or (e["kind"] == "command" and word in UTILITY_COMMANDS.get(e["name"], ())):
                e["also"] = [*e.get("also", []), f"bombadil {typed}"]
                break
    return out


# Seconds that a warning's "say undo again" holds.
ASK_STAYS = 600
# What "undo" can take with it, as `_lost` names it: a warning is said again when any of them has grown.
LOST_KINDS = ("ran_ids", "beside", "remote", "busy", "packages", "settings", "folders", "flatpaks", "fixes",
              "unfixed", "unended")


def _remote_point(desc: str) -> bool:
    """Is this the restore point that a remote session's prompt took (`bombadil snapshot --hook`)? It is not about
    anything asked on this computer."""
    return desc == "turn: remote" or desc.startswith("turn: remote:")


def _remote_ask(desc: str) -> str:
    """'turn: remote: fix the printer' -> 'fix the printer', '' when the prompt could not be read."""
    return desc.removeprefix("turn: remote").removeprefix(":").strip()


def _listed(names: list[str], most: int = 3) -> str:
    """"a, b and c", "a, b, c and 4 more"."""
    if len(names) > most:
        return f"{', '.join(names[:most])} and {len(names) - most} more"
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _own_fixes(titles: list[str]) -> str:
    named = [f"“{t if len(t) <= 60 else t[:59] + '…'}”" for t in titles]
    return f"Bombadil's own fix{'es' if len(named) > 1 else ''} {_listed(named, 2)}"


def _goes_too(lost: dict) -> str:
    """What going back takes with it, in words: "what a remote session was asked (“…”), the packages vim and htop and
    changed settings (NetworkManager)". "" when nothing does."""
    parts = []
    if lost["ran"]:
        parts.append("what ran since (" + _listed([f"“{r}”" for r in lost["ran"]], 2) + ")")
    if lost["beside"]:
        asks = [f"“{a}”" for a in lost["beside"] if a]
        other = f"the other task{'s' if len(lost['beside']) > 1 else ''}"
        parts.append(f"what {_listed(asks, 2) if asks else other} did at the same time")
    if lost["remote"]:
        asks = [f"“{a}”" for a in lost["asks"] if a]
        parts.append("what a remote session was asked (" + _listed(asks, 2) + ")" if asks else "what a remote session did")
    if lost["busy"]:
        parts.append("whatever a remote session changed while it ran")
    if lost["packages"]:
        many = len(lost["packages"]) > 1
        parts.append(f"the package{'s' if many else ''} {_listed(lost['packages'])} {'that were' if many else 'that was'} "
                     "installed, updated or removed since")
    if lost["settings"]:
        parts.append(f"settings changed since ({_listed(lost['settings'])})")
    if lost["folders"]:
        parts.append(f"what was put in {_listed(lost['folders'])} since")
    if lost["flatpaks"]:
        many = len(lost["flatpaks"]) > 1
        parts.append(f"the Flatpak app{'s' if many else ''} {_listed(lost['flatpaks'])}")
    if lost["fixes"]:
        parts.append(_own_fixes(lost["fixes"]))
    if lost["unfixed"]:        # (going back puts them in again)
        parts.append(f"the removal of {_own_fixes(lost['unfixed'])}")
    return _listed(parts, len(parts)) if parts else ""


def _unended(what: str, goes: str) -> str:
    """The warning for a turn whose end was not noted: cut off by a crash or a power-off, or from before Bombadil
    noted it."""
    named = f", which includes {goes}" if goes else ""
    return f"“{what}” has no record of when it ended, so going back takes everything changed since it began{named}."


def _snapshot_turn(desc: str) -> int | None:
    """'turn:12: install docker' -> 12."""
    m = re.match(r"turn:(\d+):", desc)
    return int(m[1]) if m else None


def _turns_of(snaps: list) -> list[tuple[int, float | None]]:
    """The turns these restore points were taken for, and when: [[12, 1767052800.0]]. One point can stand for
    several tasks that ran together (snapshots.note_stretch)."""
    return [(n, s.at) for s in snaps if (first := _snapshot_turn(s.description)) is not None
            for n in sorted({first, *snapshots.stretch_of(s.number)})]


SHARED = ("This task ran beside others on one restore point, so only your own “undo” can take them back, all of "
          "them together.")


def _ran_beside(current: int | None) -> bool:
    """Is this an agent's turn whose restore point stands for other tasks too? Its "undo" would take those back
    while they run."""
    return current is not None and len(snapshots.stretch_of(current)) > 1


def _and_the_rest(target, goes: str = "went") -> str:
    """What an undo's line says of the other tasks that ran on the same restore point."""
    others = len(set(snapshots.stretch_of(target.number)) - {_snapshot_turn(target.description)}
                 - snapshots.put_off(target.number))
    if not others:
        return ""
    one = others == 1
    verb = goes if goes == "went" or not one else "goes"
    return f" The {'task' if one else f'{others} tasks'} that ran with it {verb} back too."


def _one_thing(lost: dict) -> bool:
    """Is what _goes_too names one thing, for "goes" rather than "go"?"""
    kinds = [k for k in ("ran", "beside", "remote", "busy", "packages", "settings", "folders", "flatpaks", "fixes",
                         "unfixed") if lost[k]]
    return len(kinds) == 1 and (kinds[0] in ("ran", "beside", "remote", "busy", "folders", "unfixed")
                                or kinds[0] in ("packages", "flatpaks", "fixes") and len(lost[kinds[0]]) == 1)


def _snapshot_prompt(desc: str) -> str:
    """'turn:12: install docker' -> 'install docker'."""
    if desc.startswith("turn:") and ": " in desc:
        return desc.split(": ", 1)[1]
    return desc


def _turn_snapshot() -> int | None:
    """The restore point of the turn this runs in, when the agent is the one asking."""
    number = os.environ.get("BOMBADIL_TURN_SNAPSHOT", "")
    return int(number) if number.isdigit() else None


def _named(files: list[str], most: int = 3) -> str:
    """Files to say by name, from "<user>/Documents/a.txt": "Documents/a.txt, b.txt and 4 more"."""
    names = []
    for path in sorted(files):
        name = path.split("/", 1)[-1]
        names.append(name if len(name) <= 48 else "…/" + name.rsplit("/", 1)[-1][-40:])
    if len(names) > most:
        return f"{', '.join(names[:most])} and {len(names) - most} more"
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _are(files: list[str], one: str, many: str) -> str:
    """"notes.md is as it was", "a.txt and b.txt are as they were"."""
    return f"{_named(files)} {'is ' + one if len(files) == 1 else 'are ' + many}"


_BUSY = "a program has it open"      # as homefiles says it: worth another try once the program lets go

# Why something was left, for one file and for several.
_WHY = {
    "changed since": ("changed since", "changed since"),
    "someone else wrote it during the turn": ("you or an app wrote it meanwhile", "you or an app wrote them meanwhile"),
    "someone else wrote it during the turn, and it is gone": (
        "you or an app wrote it meanwhile, and it is gone now",
        "you or an app wrote them meanwhile, and they are gone now"),
    "a program has it open": ("a program has it open", "a program has them open"),
    "it holds other files now": ("it holds other files now", "they hold other files now"),
    "its folder is not there any more": ("its folder is not there any more", "their folders are not there any more"),
    "it is a volume of its own now": ("it is a disk of its own now", "they are disks of their own now"),
    "it holds data undo does not move": ("it holds data undo does not move", "they hold data undo does not move"),
    "it is a git repository with newer changes": ("it is a git repository with newer changes",
                                                  "they are git repositories with newer changes"),
    "it was moved from a place undo does not change": ("it was moved from a place undo does not change",
                                                       "they were moved from a place undo does not change"),
}


def _not_put_back(*outs: "homeundo.Outcome") -> str:
    """What stayed as it is, and why, as sentences to follow the others."""
    left, failed, errors = {}, {}, []
    unsure = any(out.unsure and out.files for out in outs)
    unended = dict.fromkeys(out.turn for out in outs if out.unended)
    partly = {out.turn for out in outs if out.unended and out.files}
    some = any(out.cut or out.files for out in outs)        # some files did go back, or may have
    for out in outs:
        left.update(out.left)
        failed.update(out.failed)
        if out.error and out.error not in errors:
            errors.append(out.error)
    said = ""
    for why in [*_WHY, *sorted(set(left.values()) - set(_WHY))]:
        names = [path for path, reason in left.items() if reason == why]
        if names:
            one, many = _WHY.get(why, (why, why))
            said += f" Left {_named(names)} alone: {one if len(names) == 1 else many}."
    if failed:
        said += f" Could not put back {_named(list(failed))}."
    if errors:
        lead = "Not all of your files were put back" if some else "Your files were not put back"
        said += f" {lead}: {'; '.join(errors)}."
    for turn in unended:
        if turn in partly:
            said += (f" Part of what “{turn}” changed in your files stays: no restore point was taken when that "
                     "part ended.")
        else:
            said += f" What “{turn}” changed in your files stays: no restore point was taken when it ended."
    if unsure:
        said += (" The Brain did not see everything written during that turn, so something you saved then may have "
                 "gone back too; redo brings it back.")
    return said


def _failed(out: "homeundo.Outcome | None") -> bool:
    """Did putting back go wrong, so that it has to be tried again?"""
    return out is not None and bool(out.error or out.failed)


def _busy(out: "homeundo.Outcome | None") -> bool:
    """Was something left only because a program had it open?"""
    return out is not None and _BUSY in out.left.values()


def _again(out: "homeundo.Outcome | None") -> str:
    """What to do about files that did not go back."""
    if _failed(out):
        return " Say undo to try again."
    return " Close the program and say undo again for the rest." if _busy(out) else ""


def _write_whole(path: Path, data: dict) -> None:
    """Written beside it and renamed into place, so a computer that stops meanwhile leaves the old one whole."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def _cut_off(record: dict | None, snap) -> bool:
    """Is `record` that of an "undo" of this turn that did not finish?"""
    return bool(record and record.get("cut") and record.get("turns") == [list(t) for t in _turns_of([snap])])


def _union(*records: list[dict]) -> list[dict]:
    """The files of several redo records, each path once for each pair of restore points."""
    groups: dict[tuple[int, int], list[str]] = {}
    for group in [g for record in records for g in record]:
        paths_ = groups.setdefault((group["want"], group["expect"]), [])
        paths_ += [p for p in group["paths"] if p not in paths_]
    return [{"want": want, "expect": expect, "paths": paths_} for (want, expect), paths_ in groups.items()]


def _back(out: "homeundo.Outcome", what: str) -> str:
    """What putting back did to the files: "a.txt is as it was before “X”, and b.txt, which it made, is in the
    Trash". Nothing it took away is deleted, so it says where that went. `what` is the turn as it is to be named."""
    gone = [p for p in out.files if p in out.trashed and p not in out.written]
    back = [p for p in out.files if p not in gone]
    said = f"{_are(back, 'as it was', 'as they were')} before {what}" if back else ""
    if gone:
        where = "is in the Trash" if len(gone) == 1 else "are in the Trash"
        said += (f", and {_named(gone)}, which it made, {where}" if back
                 else f"{_named(gone)}, which {what} made, {where}")
    return said


def _undone(what: str, out: "homeundo.Outcome | None") -> str:
    """The line after an undo: what goes back at the restart, and what of the files went back now."""
    system = f"System files go back to before “{what}” when you restart."
    if what == "Update":   # what an update moved to new versions, programs too, is in the restore point
        said = "The update is undone when you restart, programs included."
        if out is None or not (out.found or out.error or out.unended):
            return f"{said} Your own files stay as they are."
        files = f" {_back(out, 'the update')}." if out.files else ""
        return said + files + _not_put_back(out)
    if out is None or not (out.found or out.error or out.unended):
        return f"Undone. {system} Your home folder and apps stay as they are."
    if out.files:
        quoted = f"“{what}”"
        return f"Undone: {_back(out, quoted)}. System files follow when you restart." + _not_put_back(out)
    if out.left or out.failed or out.error or out.unended:
        return f"Undone. {system}" + _not_put_back(out)
    return f"Undone. {system} No file of yours needed putting back; projects and apps’ data are never put back."


def _read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


class Launcher:
    """Does what `match` found, without the model. Blocking; agentd calls it in a thread."""

    def __init__(self, hyprland: hypr.Hyprland | None = None, snaps: snapshots.Snapshots | None = None,
                 runner=subprocess.run, spawn=subprocess.Popen, desk: Desk | None = None,
                 sessions: "dev.Dev | None" = None, files: homeundo.HomeUndo | None = None,
                 running: "running.Running | None" = None):
        self.hypr = hyprland or hypr.Hyprland()
        self.snaps = snaps or snapshots.Snapshots()
        self.files = files      # undo for the user's own files; None leaves them as they are
        self._redone: list[tuple[int, float | None]] = []
        self.offer_redo = True      # whether the last "undo" or "redo" changed anything a Redo button could answer
        self.confirm_point: int | None = None    # the last "undo" only warned: a press on this point does it
        self._beside_told: tuple[int, float] | None = None   # agentd warned of the tasks that run together
        self.desk_state = desk if desk is not None else Desk().load()
        self.on_chat = None          # agentd: tell the bar to open or close the reading panel
        self.dev = sessions
        self.running = running      # the windows, and closing them (None: no words that need them)
        self._run = runner
        self._spawn = spawn
        self._drawer: list[str] | None = None   # what the details drawer shows, as its argv
        self.kept_install = False     # the last close_details put the drawer away over an install

    # -- words for the line while it works --

    @staticmethod
    def doing(action: Action) -> str:
        if action.kind == "session":
            return f"Starting {action.title}" if action.verb == "start" else f"Opening {action.title}"
        if action.kind == "project":
            return f"Opening {action.title}"
        if action.kind == "end":
            return f"Ending {action.title}"
        if action.kind in ("panel", "app", "mail"):
            verb = {"open": "Opening", "close": "Closing", "hide": "Putting"}[action.verb]
            return f"{verb} {action.title}" + (" away" if action.verb == "hide" else "")
        if action.kind in CLOSING:
            return f"Closing {action.title}"
        if action.kind == "model":
            return f"Switching to {action.title or action.target}"
        if action.kind == "effort":
            return f"Setting {(action.title or action.target).lower()} effort"
        if action.kind == "modelcard":
            return "Opening model and effort"
        if action.kind == "picture":
            return f"Drawing {action.title}"
        if action.kind == "widget":
            if action.verb == "keep":
                return f"Keeping {action.title} on the desk"
            return f"Putting {action.title} " + ("on the desk" if action.verb == "open" else "away")
        if action.kind == "messages":
            return {"connected": f"Opening {action.title}", "today": "Looking at your day"}.get(
                action.target, "Looking at your messages")
        if action.kind == "connect":
            return f"Setting up {action.title}"
        if action.kind == "noticed":
            return "Hiding Noticed" if action.verb == "hide" else "Opening Noticed"
        if action.kind == "note":
            return "Noting it" if action.verb == "add" else "Opening your notes"
        return {"undo": "Undoing the last change", "redo": "Putting it back",
                "history": "Opening the history", "hide": "Putting things away",
                "lock": "Locking the screen", "sleep": "Going to sleep", "restart": "Restarting",
                "shutdown": "Shutting down",
                "wifi": "Opening Wi-Fi", "bluetooth": "Opening Bluetooth", "wifi_on": "Turning the Wi-Fi on",
                "bluetooth_on": "Turning Bluetooth on", "password": "Opening the password",
                "sound": "Checking the sound", "brightness": "Checking the brightness",
                "brightness_up": "Turning the brightness up", "brightness_down": "Turning the brightness down",
                "power_saver": "Saving power", "power_balanced": "Balancing the power",
                "power_full": "Going to full power", "battery": "Checking the battery",
                "settings": "Opening settings", "display": "Opening display settings",
                "power_settings": "Checking the power",
                "stop": "Stopping", "signin": "Signing in",
                "remote": "Starting remote control", "install": "Opening the installer",
                "remotestatus": "Looking at remote control", "remotestop": "Turning remote control off",
                "commands": "Listing the commands",
                "provider": f"Switching to {action.title or action.target}",
                "volume_up": "Turning the volume up", "volume_down": "Turning the volume down",
                "mute": "Muting the sound", "unmute": "Unmuting the sound",
                "brain": "Opening the Brain", "whyhere": "Looking it up", "version": "Looking it up",
                "tips": "Opening Tips",
                "holding": "Looking at what I am holding", "memory": "Looking at what I know about you",
                "newkey": "Making a new recovery key", "showkey": "Looking for your recovery key",
                "desk": "Changing the desk", "widgets": "Opening the widgets",
                "chat": "Opening the conversation", "closechat": "Closing the conversation",
                "update": "Updating", "updates": "Looking at what is waiting",
                "send": "Sending is yours"}.get(action.kind, "On it")

    @staticmethod
    def failed(action: Action) -> str:
        if action.kind in ("session", "project"):
            return f"Could not open {action.title}"
        if action.kind == "end":
            return f"Could not end {action.title}"
        if action.kind in ("panel", "app", "mail"):
            verb = {"open": "open", "close": "close", "hide": "put away"}.get(action.verb, action.verb)
            return f"Could not {verb} {action.title or action.target}"
        if action.kind in CLOSING:
            return f"Could not close {action.title}"
        if action.kind == "picture":
            return f"Could not draw {action.title}"
        if action.kind == "widget":
            if action.verb == "keep":
                return f"Could not keep {action.title or action.target} on the desk"
            return (f"Could not put {action.title or action.target} "
                    + ("on the desk" if action.verb == "open" else "away"))
        if action.kind == "messages":
            return {"connected": "Could not open what is connected", "today": "Could not read your calendar"}.get(
                action.target, "Could not read your messages")
        if action.kind == "connect":
            return f"Could not set up {action.title}"
        if action.kind == "noticed":
            return "Could not hide Noticed" if action.verb == "hide" else "Could not open Noticed"
        if action.kind == "note":
            return "Could not write that note" if action.verb == "add" else "Could not open your notes"
        return {"undo": "Could not undo", "redo": "Could not redo", "history": "Could not open the history",
                "hide": "Could not put things away",
                "lock": "Could not lock the screen", "sleep": "Could not go to sleep", "restart": "Could not restart",
                "shutdown": "Could not shut down", "wifi": "Could not open Wi-Fi",
                "bluetooth": "Could not open Bluetooth", "wifi_on": "Could not turn the Wi-Fi on",
                "bluetooth_on": "Could not turn Bluetooth on", "password": "Could not open the password",
                "sound": "Could not check the sound", "brightness": "Could not check the brightness",
                "brightness_up": "Could not change the brightness",
                "brightness_down": "Could not change the brightness",
                "power_saver": "Could not change the power", "power_balanced": "Could not change the power",
                "power_full": "Could not change the power", "battery": "Could not check the battery",
                "settings": "Could not open settings", "display": "Could not open display settings",
                "power_settings": "Could not check the power",
                "remote": "Could not start remote control", "install": "Could not open the installer",
                "remotestatus": "Could not check remote control", "remotestop": "Could not turn remote control off",
                "commands": "Could not list the commands",
                "volume_up": "Could not change the volume", "volume_down": "Could not change the volume",
                "mute": "Could not mute the sound", "unmute": "Could not unmute the sound",
                "brain": "Could not open the Brain", "whyhere": "Could not look it up",
                "version": "Could not look it up",
                "tips": "Could not open Tips",
                "holding": "Could not look at what I am holding", "memory": "Could not look at what I know",
                "newkey": "Could not make a new recovery key", "showkey": "Could not show your recovery key",
                "desk": "Could not change the desk", "widgets": "Could not open the widgets",
                "chat": "Could not open the conversation", "closechat": "Could not close the conversation",
                "update": "Could not update", "updates": "Could not look at what is waiting"}.get(
                    action.kind, "That did not work")

    def run(self, action: Action) -> tuple[bool, str]:
        fn = getattr(self, f"_{action.kind}", None)
        if fn is None:
            return False, f"Nothing here can {action.kind} yet."
        try:
            return fn(action)
        except Exception as e:  # noqa: BLE001 - one plain line, whatever broke
            return False, f"{self.failed(action)}: {_reason(e)}"

    # -- panels and apps --

    def _terminals(self, a: Action) -> tuple[bool, str]:
        running = self._running_or_raise()
        done = running.close_terminals() if a.target == "all" else running.close_terminal(int(a.target))
        return done.ok, done.text

    def _window(self, a: Action) -> tuple[bool, str]:
        done = self._running_or_raise().close_front()
        return done.ok, done.text

    def _running_or_raise(self) -> "running.Running":
        if self.running is None:
            raise RuntimeError("the windows cannot be read here")
        return self.running

    def _panel(self, a: Action) -> tuple[bool, str]:
        if a.verb == "close" and a.target == "terminal" and self.running is not None:
            # "close terminal" closes one; "hide terminal" is what puts the drawer away.
            done = self.running.close_terminal()
            return done.ok, done.text
        if a.verb == "close":
            a.verb = "hide"
        out = self.hypr.panel(a.target, show=a.verb == "open")
        if a.verb == "open":
            return True, f"Opened {a.title}" + (", it is still starting." if "starting" in out else ".")
        return True, f"Put {a.title} away."

    def _app(self, a: Action) -> tuple[bool, str]:
        if a.target == MAIL_APP and a.verb == "open" and (apps.own_dir(MAIL_APP) / "main.qml").exists():
            raise RuntimeError(MAIL_SHADOWED)   # app_dir would run it in place of the real window
        placement = _placement()
        if placement is not None:
            # The app kit's drawers: each app slides in from its own special workspace.
            fn = {"open": placement.show, "hide": placement.hide, "close": placement.close}[a.verb]
            said = fn(a.target)
            if a.verb == "close" and "could not be killed" in said:
                return False, f"{self.failed(a)}: {said}"
            done = {"open": True, "hide": said.endswith(" hidden"),
                    "close": said.endswith(" closed") or " was killed" in said}[a.verb]
            if not done:
                # Nothing to put away or close (not on screen, not running): say what placement found.
                if said.startswith(a.target + " "):
                    said = (a.title or a.target) + said[len(a.target):]
                return True, said[:1].upper() + said[1:] + "."
        elif a.verb == "open":
            if _app_running(a.target):
                self._focus_class(f"bombadil-app-{a.target}")
            else:
                self.hypr.place_app(a.target)   # its own spot, before the window maps
                apps.run(a.target)
        elif a.verb == "close":
            self._run(["pkill", "-f", f"bombadil-app run {a.target}$"], capture_output=True, check=False)
        else:
            return True, f"{a.title} has no drawer to put away yet."
        past = {"open": "Opened", "close": "Closed", "hide": "Put"}[a.verb]
        return True, f"{past} {a.title}" + (" away." if a.verb == "hide" else ".")

    # -- mail --

    def _mail(self, a: Action) -> tuple[bool, str]:
        if a.verb != "open":
            return self._app(Action("app", MAIL_APP, a.verb, a.title))
        self.open_mail()
        return True, "Opened Mail."

    def _send(self, a: Action) -> tuple[bool, str]:
        # agentd says this only when a draft waits (is_send_word); the press itself is not here. The window
        # comes in on the draft, so that what the line points at is there to be pointed at. A draft that is not
        # mail (a reply, a ticket) is on a card in the bar, and a button on a page has the agent's pointer on
        # it in the browser: both are already in front of the person, and the Mail window would only cover
        # them.
        if a.verb in ("proposal", "page"):
            return True, SEND_LINE
        try:
            self.open_mail(**({"view": "drafts", "id": a.target} if a.target else {"view": "drafts"}))
        except Exception as e:  # noqa: BLE001 - the line is still true of the window the person has
            print(f"launcher: the Mail window: {_reason(e)}", file=sys.stderr)
        return True, SEND_LINE

    def open_mail(self, **show) -> None:
        """The Mail window, on a view ("all" unless told). The service is asked first, so the window
        finds the request waiting when it opens, or, already open, is pushed to it; a service that
        is not there costs a moment at most, and the window says so itself."""
        try:
            ask_mail_to_show(**show)
        except mail_client.MailUnavailable:
            pass   # the window says so itself
        except mail_client.MailError as e:
            print(f"launcher: mail would not show that: {e}", file=sys.stderr)   # the window still opens
        self.open_mail_window()

    def open_mail_window(self) -> None:
        """Slide the Mail window in (the app kit's drawer when there is one), or bring it forward."""
        if (apps.own_dir(MAIL_APP) / "main.qml").exists():
            # app_dir would run it instead of the real one, and its Send would be a press.
            raise RuntimeError(MAIL_SHADOWED)
        placement = _placement()
        if placement is not None:
            placement.show(MAIL_APP)
        elif _app_running(MAIL_APP):
            self._focus_class(f"bombadil-app-{MAIL_APP}")
        else:
            self.hypr.place_app(MAIL_APP)
            apps.run(MAIL_APP)

    def _focus_class(self, cls: str) -> None:
        if self.hypr.available:
            self.hypr.dispatch(f'hl.dsp.focus({{ window = "class:^({cls})$" }})')

    # -- the desk --

    def _desk(self, _a: Action) -> tuple[bool, str]:
        return self.desk_state.apply("toggle")

    def _widgets(self, _a: Action) -> tuple[bool, str]:
        return self.desk_state.apply("widgets")

    def _chat(self, _a: Action) -> tuple[bool, str]:
        return self._reader("open", "Here is the conversation.")

    def _closechat(self, _a: Action) -> tuple[bool, str]:
        return self._reader("close", "Put the conversation away.")

    def _reader(self, op: str, said: str) -> tuple[bool, str]:
        """The reading panel is the bar's: agentd tells it (on_chat)."""
        if self.on_chat is None:
            return False, "There is no bar to draw it on."
        self.on_chat(op)
        return True, said

    def _widget(self, a: Action) -> tuple[bool, str]:
        return self.desk_state.apply({"open": "show", "keep": "keep"}.get(a.verb, "hide"), a.target)

    def _hide(self, _a: Action) -> tuple[bool, str]:
        if not self.hypr.available:
            return True, "Nothing to put away."
        hidden = []
        for m in json.loads(self.hypr.request("j/monitors")):
            name = (m.get("specialWorkspace") or {}).get("name", "")
            if name.startswith("special:"):
                if not m.get("focused", True):
                    self.hypr.dispatch(f'hl.dsp.focus({{ monitor = "{m.get("name", "")}" }})')
                self.hypr.dispatch(f'hl.dsp.workspace.toggle_special("{name.removeprefix("special:")}")')
                hidden.append(name)
        return True, "Put everything away." if hidden else "Nothing to put away."

    # -- coding sessions --

    def _sessions_or_raise(self) -> "dev.Dev":
        if self.dev is None:
            raise RuntimeError("coding sessions are not running here")
        return self.dev

    def _session(self, a: Action) -> tuple[bool, str]:
        d = self._sessions_or_raise()
        if a.verb == "start":
            return d.open(a.tool, a.target, a.role)
        s = d.sessions.get(a.target)
        if s is None:
            return False, f"{a.title} is gone."
        return d.bring(s)

    def _project(self, a: Action) -> tuple[bool, str]:
        d = self._sessions_or_raise()
        folder = d.project(a.target)
        if folder is None:
            return False, f"{a.title} is not in your Projects folder any more."
        return d.open_project(folder)

    def _end(self, a: Action) -> tuple[bool, str]:
        d = self._sessions_or_raise()
        s = d.sessions.get(a.target) if a.target else None
        if s is None or s.state == "ended":
            return False, (f"{a.title[:1].upper()}{a.title[1:]} is not running." if a.role
                           else f"Nothing runs on {a.title}.")
        return d.end(s)

    def _choose(self, a: Action) -> tuple[bool, str]:
        verb = "end " if a.verb == "end" else ""
        return False, f"{a.title[:1].upper()}{a.title[1:]}: say which, as in “{verb}{a.target} {a.role}”."

    def _sessions(self, _a: Action) -> tuple[bool, str]:
        self.details([_bombadil(), "dev", "list"])
        return True, "Opened the list of coding sessions."

    def _noticed(self, _a: Action) -> tuple[bool, str]:
        # agentd hands "noticed" to the loop service before it gets here; this is only what is
        # left when the service is not running (it failed to start, or the loop is off).
        return False, "Noticed is not running."

    # -- notes --

    def _note(self, a: Action) -> tuple[bool, str]:
        # agentd writes notes and picks the meeting's file before it gets here (AgentD._note); this answers the
        # word "note" with today's file, which is all there is without a calendar.
        if a.verb == "add":
            return False, "Notes are written by Bombadil's own service, which is not running."
        return self.open_notes(notes.day_place(datetime.now()))     # noqa: DTZ005  (the person's own clock)

    def open_notes(self, place: "notes.Place") -> tuple[bool, str]:
        """Show the file a note would go to now, else today's last one, in the drawer."""
        path = notes.file_to_open(place, datetime.now())     # noqa: DTZ005
        if path is None:
            return True, notes.NONE_YET
        return self.open_thing("path", str(path))

    # -- the brain --

    def _brain(self, a: Action) -> tuple[bool, str]:
        ref = this.resolve(self.hypr)
        try:
            # Asked first, so the window finds the thing waiting when it opens (or, already
            # open, is pushed to it).
            shown = brain_client.request("show", ref=ref or str(paths.home()))
        except brain_client.BrainUnavailable as e:
            return False, _down(e)
        except brain_client.BrainError as e:
            return False, _said(e) or f"{self.failed(a)}."
        self.open_brain()
        title = _shown_title(shown) if ref else ""
        return True, f"Opened the Brain on {title}." if title else "Opened the Brain."

    def open_brain(self) -> None:
        """The Brain window: the app kit's drawer when there is one, else its own window,
        brought forward when it is already open."""
        placement = _placement()
        if placement is not None:
            placement.show(BRAIN_APP)
        elif _app_running(BRAIN_APP):
            self._focus_class(f"bombadil-app-{BRAIN_APP}")
        else:
            apps.run(BRAIN_APP)

    # -- the tips --

    def _tips(self, _a: Action) -> tuple[bool, str]:
        self.open_tips()
        return True, "Opened Tips."

    def open_tips(self) -> None:
        """The Tips window, the way the Brain's is opened: the kit's drawer when there is one, else its own
        window, brought forward when it is already open. Which tip it shows is the app's to read (the tip
        agentd keeps in tips.json); the words only open it."""
        placement = _placement()
        if placement is not None:
            placement.show(TIPS_APP)
        elif _app_running(TIPS_APP):
            self._focus_class(f"bombadil-app-{TIPS_APP}")
        else:
            apps.run(TIPS_APP)

    def _whyhere(self, a: Action) -> tuple[bool, str]:
        ref = this.resolve(self.hypr)
        if not ref:
            return False, "Nothing is in front to ask about."
        try:
            answer = brain_client.request("why", ref=ref)
        except brain_client.BrainUnavailable as e:
            return False, _down(e)
        except brain_client.BrainError as e:
            return False, _said(e) or f"{self.failed(a)}."
        return True, _said(answer) or "The brain does not know this yet."

    def _version(self, a: Action) -> tuple[bool, str]:
        return True, version.version_line()

    # -- undo --

    # A rollback swaps the root at the next boot. Until then the running system still has
    # what was undone, and a restore point taken now would bring it back, so the marker of
    # the last undo stays until a restart has applied it.

    def _undo_marker(self) -> Path:
        return paths.state_dir() / "undo.json"

    def _marker(self) -> dict | None:
        try:
            m = json.loads(self._undo_marker().read_text())
            int(m["snapshot"])
            return m
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _write_marker(self, m: dict) -> None:
        _write_whole(self._undo_marker(), m)

    def last_undo(self) -> int | None:
        m = self._marker()
        return int(m["snapshot"]) if m else None

    @staticmethod
    def _pending(m: dict | None) -> bool:
        """Is this undo still waiting for a restart?"""
        return bool(m and m.get("boot") and m.get("boot") == _boot_id())

    def clear_undo(self) -> None:
        """A new turn starts a new history: the next undo takes back that turn, and there is nothing to redo. Not
        while an undo still waits for its restart, which takes back this turn's system changes too."""
        if self._pending(self._marker()):
            return
        self._forget_redo()
        try:
            self._undo_marker().unlink()
        except OSError:
            pass

    def undo_marker(self) -> dict | None:
        """The marker of the last undo as it is now, for skip_restore_point."""
        return self._marker()

    def skip_restore_point(self, snapshot: int | None, before: dict | None) -> None:
        """A turn took a restore point and changed nothing (the account's limit stopped it at once).
        Undo must go past that empty point rather than say "Undone" and change nothing: put back
        the marker the turn cleared (`before`), or, with none, mark the point itself as already
        undone, which is how the next undo knows to start below it. An undo still waiting for its
        restart already covers this point: it has nothing to add, so it is not "newer" (see _undo). A turn that nobody
        has taken back keeps its place: one that waits below this point for that undo to say so, and one above it that
        began meanwhile (a coding session has restore points of its own)."""
        try:
            listed = self.snaps.list(limit=200) if snapshot is not None else []
            turns = [s.number for s in listed if s.description.startswith("turn:")]
            # A script the narrator saw no step of can still have changed files: such a turn is not empty.
            point = next((s for s in listed if s.number == snapshot), None)
            if point is not None and self.files is not None and self.files.available and self.files.changed(point):
                return
        except Exception as e:  # noqa: BLE001 - it ends a turn, whatever snapper says
            print(f"undo: {type(e).__name__}: {e}", file=sys.stderr)
            turns = []
        if any(n > snapshot for n in turns):
            return
        if before is not None:
            seen = max(int(before["snapshot"]), int(before.get("covered") or 0))
            if self._pending(before) and snapshot is not None and not any(seen < n < snapshot for n in turns):
                before = {**before, "covered": max(int(before.get("covered") or 0), int(snapshot))}
            self._write_marker(before)
        elif snapshot is not None:
            self._write_marker({"snapshot": int(snapshot), "what": "", "boot": None, "t": time.time()})

    def undone_turns(self) -> list[tuple[int, float | None]]:
        """The turns that the last "undo" took back, and when each began: the one it went back to before, or those it
        found covered already."""
        turns = (self._marker() or {}).get("turns")
        return [(t[0], t[1]) for t in turns if isinstance(t, list) and len(t) == 2] if isinstance(turns, list) else []

    def undo_waits(self) -> bool:
        """Has the last undo yet to be applied by a restart?"""
        return self._pending(self._marker())

    def undoes(self) -> int | None:
        """The number of the turn that "undo" takes back now, None when there is none (or one waits for its restart).
        Blocking."""
        target = self.undo_target()
        return None if target is None else _snapshot_turn(target.description)

    def undo_target(self):
        """The restore point of the newest turn asked here that "undo" would take back now, None when there is none. A
        remote session's points are not this computer's turns: a press on one of those rows warns of them. Blocking."""
        if not self.snaps.available:
            return None
        m = self._marker()
        if self._pending(m):
            return None
        warned = snapshots.warned()
        snaps = [s for s in self.snaps.list(limit=200)
                 if not _remote_point(s.description) and s.number not in warned]
        if m is not None and any(s.number not in set(m.get("filed") or []) for s in self._since(m, snaps)):
            return None     # "undo" would take those up first: no one turn to name
        for snap in reversed(snaps):
            if snap.description.startswith("turn:") and (m is None or snap.number < int(m["snapshot"])):
                return snap
        return None

    # What "undo" takes back is the action it was offered for: going back to a restore point also takes everything that
    # changed after it, so when something else has, it is named first and "undo" is asked again.

    def _ask_path(self) -> Path:
        return paths.state_dir() / "undo_ask.json"

    def _ask(self) -> dict | None:
        """The warning "undo" last gave, while it still holds: since this start of the computer, and not long ago."""
        try:
            ask = json.loads(self._ask_path().read_text())
            int(ask["target"])
            old = time.time() - float(ask["t"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return ask if ask.get("boot") == _boot_id() and old < ASK_STAYS else None

    def told_beside(self, point: int) -> None:
        """agentd has said that undo takes back every task that ran together on restore point `point`, and asked
        for it again: the undo that follows does not say it a second time."""
        self._beside_told = (point, time.monotonic())

    def _lost(self, target, snaps: list, m: dict | None, running: set) -> dict:
        """What going back to `target` takes with it besides what it did itself: a remote session's later asks, and
        the packages, settings, files of /usr/local and /opt and Flatpak apps changed since it was over. Also what
        somebody else changed while it ran, as far as that can be told: what the tasks beside it did, a remote session
        that was working, and packages that none of its tasks asked pacman for. A turn whose end was not noted has
        everything since it began named. `running` holds the restore points of what runs now, which is not over.
        What an earlier undo went back over, from its restore point to when it was asked, was that undo's own, or was
        said then. A fix of Bombadil's own put in since is named too: it lives on the system's disk."""
        below = int(m["snapshot"]) if m else None
        number = target.number
        later = [s for s in snaps if s.number > number and _remote_point(s.description)
                 and (below is None or s.number < below)]
        remote = _remote_point(target.description)
        end = None if remote or number in running else snapshots.ended(number)
        unended = not remote and number not in running and end is None
        at = target.at if remote or unended else end       # None: it runs now, so nothing is after it yet
        taken = None
        if m is not None and m.get("what") and m.get("t"):   # a marker with no words went back over nothing
            back = next((s.at for s in self.snaps.list(limit=200) if s.number == below), None)
            taken = (back, float(m["t"])) if back else None
        packages = changes.packages(at, taken) if at else []
        units = None if remote or target.at is None else snapshots.units_on(number)
        if units is not None:
            beside_them = changes.outside(target.at, end or time.time(), units, taken)
            packages = list(dict.fromkeys([*beside_them, *packages]))
        beside = []
        told = self._beside_told
        if not remote and number not in running and not (told and told[0] == number
                                                        and time.monotonic() - told[1] < ASK_STAYS):
            asks = {t.get("n"): t.get("ask") or "" for t in snapshots.turns_on(number)}
            put_off = snapshots.put_off(number)        # ... did nothing: it is beside nothing, and nothing is beside it
            did = [n for n in snapshots.stretch_of(number) if n not in put_off]
            if len(did) > 1:
                beside = [asks.get(n, "") for n in did if n != _snapshot_turn(target.description)]
        return {"ran": [], "ran_ids": [], "beside": beside, "remote": [s.number for s in later],
                "asks": [_remote_ask(s.description) for s in later],
                "busy": [number] if not remote and snapshots.remote_busy(number) else [],
                "packages": packages,
                "settings": changes.settings(at, taken) if at else [],
                "folders": changes.folders(at, taken) if at else [],
                "flatpaks": changes.flatpaks(at, taken) if at else [],
                "fixes": changes.fixes(at, taken) if at else [],
                "unfixed": changes.unfixed(target.at, at, taken) if at and target.at else [],
                "unended": [number] if unended else []}

    @staticmethod
    def _told(ask: dict | None, target, lost: dict, current: int | None) -> bool:
        """Has whoever asks now been told all of this already? What an agent was told in a turn has not been said
        to the person."""
        if not ask or ask["target"] != target.number or current is None and ask.get("by_turn"):
            return False
        return all(set(lost[k]) <= set(ask.get(k) or []) for k in LOST_KINDS)

    def _warn(self, ask: dict | None, target, lost: dict, text: str, current: int | None) -> tuple[bool, str]:
        """Say what "undo" would take with it, and keep it: asked again, it does it. `current` is the turn that was
        told, which changed nothing: a later "undo" is not about it (turn_over keeps that once the turn is done)."""
        asked_in = set((ask or {}).get("asked_in") or []) | ({current} if current else set())
        _write_whole(self._ask_path(), {"target": target.number, "asked_in": sorted(asked_in), "boot": _boot_id(),
                                        "t": time.time(), "by_turn": current is not None,
                                        **{k: lost[k] for k in LOST_KINDS}})
        self.confirm_point = target.number
        return False, text

    def turn_over(self, number: int, changed: bool) -> None:
        """The turns on restore point `number` are over. One that heard what an undo would take and changed nothing is
        never what "undo" is about; one that did something else as well is a turn like any other."""
        try:
            ask = json.loads(self._ask_path().read_text())
            told = [int(n) for n in ask.get("asked_in") or []]
        except (OSError, ValueError, TypeError, AttributeError):
            return
        if number not in told:
            return
        if not changed and not self._files_changed(number):
            snapshots.note_warned(number)
        _write_whole(self._ask_path(), {**ask, "asked_in": [n for n in told if n != number]})

    def _files_changed(self, number: int) -> bool:
        """A script the narrator saw no step of can still have changed files in the home folder."""
        if self.files is None or not self.files.available:
            return False
        try:
            point = next((s for s in self.snaps.list(limit=200) if s.number == number), None)
            return point is not None and bool(self.files.changed(point))
        except Exception as e:  # noqa: BLE001 - it ends a turn, whatever snapper says
            print(f"undo: {type(e).__name__}: {e}", file=sys.stderr)
            return True

    def _warning(self, target, lost: dict) -> str:
        goes = _goes_too(lost)
        if _remote_point(target.description):
            ask = _remote_ask(target.description)
            asked = f"a remote session was asked “{ask}”" if ask else "a remote session's ask"
            also = f" That also takes back {goes}." if goes else ""
            return (f"Undo would go back to before {asked}, not before something you asked here.{also} "
                    "Say undo again to do it.")
        what = _snapshot_prompt(target.description)
        if lost["unended"]:
            return f"{_unended(what, goes)} Say undo again to do it."
        return f"Going back to before “{what}” also takes back {goes}. Say undo again to do it."

    def _ran_after(self, snaps: list, point: int, m: dict | None):
        """The newest turn asked here after restore point `point` that "undo" has not taken back, None when there is
        none."""
        taken: set = set()
        if m is not None:
            filed, asked = set(m.get("filed") or []), set(m.get("asked") or [])
            at, covered = int(m["snapshot"]), int(m.get("covered") or 0)
            taken = {s.number for s in snaps
                     if s.number == at or s.number in filed or at < s.number <= covered and s.number not in asked}
        return next((s for s in reversed(snaps) if s.number > point and s.number not in taken
                     and _snapshot_turn(s.description) is not None), None)

    def _aimed(self, point: int, snaps: list, m: dict | None):
        """The restore point that a press or a warning named: (target, "") to go back to it, (None, why) when going
        back to it is no longer what "undo" would do, and (None, "") for a turn that ran since the last undo, which is
        taken back as any "undo" takes it."""
        if m is not None and (point in set(m.get("filed") or [])
                              or point == int(m["snapshot"]) and int(m.get("owed") or 0) != point):
            return None, "That is undone already" + (", once you restart." if self._pending(m) else ".")
        newer = self._ran_after(snaps, point, m)
        if newer is not None:
            return None, f"“{_snapshot_prompt(newer.description)}” ran after that, so it goes first: say undo."
        if m is not None and point >= int(m["snapshot"]):
            return None, ""
        target = next((s for s in snaps if s.number == point), None)
        return target, "" if target is not None else "That restore point is gone, so there is nothing to go back to."

    def undo_would_ask(self, a: Action, running: int | None = None) -> str | None:
        """What "undo" would say first, changing nothing, else None. agentd asks before it stops what runs, on
        restore point `running`: a task that is stopped does not come back."""
        _, text = self._undo(a, ask_only=True, running=running)
        return text if self.confirm_point is not None else None

    def _undo(self, a: Action, ask_only: bool = False, running: int | None = None) -> tuple[bool, str]:
        self.offer_redo = False     # until something is changed
        self.confirm_point = None
        if not self.snaps.available:
            if Path("/run/archiso").exists():
                return False, "Undo starts once Bombadil is installed. The live system keeps no restore points."
            return False, "Undo is off here: this system keeps no restore points."
        m = self._marker()
        before = int(m["snapshot"]) if m else None
        snaps = self.snaps.list(limit=200)
        # "Undo that" said to the agent runs in a turn of its own, whose restore point is the newest: it is what is
        # being undone from, not a turn to go back to.
        current = _turn_snapshot()
        if _ran_beside(current):
            return False, SHARED
        if current is not None:
            snaps = [s for s in snaps if s.number < current]
        ask = self._ask()
        # A turn that only heard the warning changed nothing: "undo" is not about it.
        skip = snapshots.warned() | set((ask or {}).get("asked_in") or [])
        snaps = [s for s in snaps if s.number not in skip]
        # A button names the restore point its line was about, and "undo" said again means the one warned about.
        point = a.point
        if not point and ask and self._ran_after(snaps, int(ask["target"]), m) is None:
            point = int(ask["target"])
        target = None
        if point:
            target, why = self._aimed(point, snaps, m)
            if why:
                return False, why
        # Turns whose files are put back already (filed), and turns that only undid something (asked), whose
        # other changes are still to be taken back.
        filed = set(m.get("filed") or []) if m else set()
        asked = set(m.get("asked") or []) if m else set()
        covered = int(m.get("covered") or 0) if m else 0
        notes: list = []
        if target is None:
            if m is not None:
                # Turns since that undo. While it waits for a restart they run on the old root, which the restart
                # replaces: the system part of them is covered already. Their files are not, so those are put back
                # now, a turn at a time.
                since = self._since(m, snaps)
                if since and ask_only:
                    return True, ""     # their files go back first, one turn at a time: nothing of the system
                if since:
                    said = self._undo_since(m, since, filed, asked, current, notes)
                    if said is not None:
                        return said
            # Each undo goes one turn further back until a new turn runs.
            for snap in reversed(snaps):
                if before is not None and snap.number >= before:
                    continue
                if snap.description.startswith("turn:"):
                    target = snap
                    break
        if target is None:
            if m is not None and filed != set(m.get("filed") or []) and not ask_only:
                m.update(filed=sorted(filed))
                self._write_marker(m)
            return False, "Nothing to undo yet." + _not_put_back(*notes)
        lost = self._lost(target, snaps, m, {running, current} - {None})
        goes = _goes_too(lost)
        if (goes or lost["unended"] or _remote_point(target.description)) \
                and not self._told(ask, target, lost, current):
            return self._warn(ask, target, lost, self._warning(target, lost) + _not_put_back(*notes), current)
        if ask_only:
            return True, ""
        self.snaps.rollback(target.number)
        aside = getattr(self.snaps, "kept", "")
        what = _snapshot_prompt(target.description)
        # "owed": its system part is done, its files not yet. So if putting them back stops half way, or goes
        # wrong, "undo" takes them up again before it goes further back.
        marker = {"snapshot": target.number, "what": what, "turns": _turns_of([target]), "boot": _boot_id(),
                  "t": time.time(), "owed": target.number}
        filed.discard(target.number)
        # Turns whose files are back already are not turns "since" this undo, and neither are the remote asks and the
        # turns that only heard a warning, which go with it.
        covered = max([covered, before or 0, current or 0, *filed, *lost["remote"],
                       *((ask or {}).get("asked_in") or [])])
        if covered:
            marker["covered"] = covered
        if filed:
            marker["filed"] = sorted(filed)
        if asked:
            marker["asked"] = sorted(asked)
        # Written before the files are put back, which can take a while: the system part is done already.
        self._write_marker(marker)
        prior = self._read_redo()
        self._remember_redo(target, m, marker, None, system=True, aside=aside, prior=prior)
        out = self._files_of(target, lambda pairs: self._remember_redo(
            target, m, marker, None, system=True, aside=aside, prior=prior, cut=pairs))
        if not (_failed(out) or _busy(out)):
            del marker["owed"]
            self._write_marker(marker)
        elif _busy(out):
            marker["held"] = target.number      # tried once: the next undo gives it up if it is held still
            self._write_marker(marker)
        unsure = self._note_asked(marker, current)
        self._remember_redo(target, m, marker, out, system=True, aside=aside, prior=prior)
        self._ask_path().unlink(missing_ok=True)
        self.offer_redo = True
        went = f" {goes[0].upper()}{goes[1:]} {'goes' if _one_thing(lost) else 'go'} back too." if goes else ""
        rest = "" if lost["beside"] else _and_the_rest(target)     # (`went` names them then)
        return True, _undone(what, out) + rest + went + _again(out) + _not_put_back(*notes) + unsure

    @staticmethod
    def _since(m: dict, snaps: list) -> list:
        """The turns whose files the marker of the last undo has yet to put back, oldest first: those that ran since
        it, and the one it could not finish ("owed")."""
        before, covered = int(m["snapshot"]), int(m.get("covered") or 0)
        asked, owed = set(m.get("asked") or []), int(m.get("owed") or 0)
        return [s for s in snaps if s.description.startswith("turn:")
                and (s.number == owed or s.number > before and (s.number > covered or s.number in asked))]

    def _undo_since(self, m: dict, since: list, filed: set, asked: set, current: int | None,
                    notes: list) -> tuple[bool, str] | None:
        """Put back the files of the newest turn since the last undo that changed any. None when there is nothing
        of theirs to say, so undo goes a step further back; `notes` collects what was left on the way."""
        waits = self._pending(m)
        covered = int(m.get("covered") or 0)
        owed, held = int(m.get("owed") or 0), int(m.get("held") or 0)
        for snap in reversed(since):
            if snap.number in filed:
                continue
            was = dict(m)       # as it is before this step, for "redo"
            prior, begun = self._read_redo(), []

            def starting(pairs, snap=snap, was=was, prior=prior, begun=begun):
                begun.append(pairs)
                self._remember_redo(snap, was, m, None, system=False, prior=prior, cut=pairs)

            out = self._files_of(snap, starting)
            if begun and out is not None and not (out.files or out.cut):
                self._put_redo(prior)       # nothing moved: "redo" is still about the undo before
            broke = _failed(out)
            busy = out is not None and bool(_busy(out))
            # The next undo tries it again when it went wrong, and when a program held some of it: while the rest
            # moves, or the first time (not for ever: a program may hold a database open all day).
            again = broke or (busy and (bool(out.files) or held != snap.number))
            if again:
                if busy:
                    m["held"] = snap.number
            else:
                filed.add(snap.number)
                if snap.number == owed:
                    m.pop("owed", None)
                if snap.number == held:
                    m.pop("held", None)
            if out is None:
                continue
            what = _snapshot_prompt(snap.description)
            tail = " Its system changes go when you restart, with the rest." if waits else ""
            if out.files:
                m.update(filed=sorted(filed), turns=_turns_of([snap]))
                self._write_marker(m)
                unsure = self._note_asked(m, current)
                self._remember_redo(snap, was, m, out, system=False, prior=prior)
                self.offer_redo = True
                quoted = f"“{what}”"
                return True, (f"{_back(out, quoted)}.{tail}" + _and_the_rest(snap) + _again(out)
                              + _not_put_back(*notes, out) + unsure)
            if broke or busy:
                m.update(filed=sorted(filed))
                self._write_marker(m)
                if out.cut:
                    self._remember_redo(snap, was, m, out, system=False, prior=prior)
                    unsure = self._note_asked(m, current)       # or "undo" again would re-apply what it undid
                    self.offer_redo = True
                    return True, (f"Putting back the files of “{what}” did not finish; say undo to try again."
                                  + _not_put_back(*notes, out) + unsure)
                then = ("say undo to try again" if broke
                        else "close the program and say undo again" if again else "say undo again to go further back")
                if _cut_off(prior, snap):       # part of it is back already: that undo was cut off
                    self.offer_redo = True
                    return True, (f"Putting back the files of “{what}” is not finished; {then}."
                                  + _not_put_back(*notes, out))
                return True, f"Nothing of “{what}” was put back; {then}." + _not_put_back(*notes, out)
            if out.found and _cut_off(prior, snap):
                # An undo that was cut off had got as far as it could. Saying so, and not going on to an older turn
                # as if this one had nothing, leaves "redo" about this one.
                m.update(filed=sorted(filed), turns=_turns_of([snap]))
                self._write_marker(m)
                self.offer_redo = True
                said = (f"The undo of “{what}” that was cut off had got as far as it could." if out.left
                        else f"The files of “{what}” are as they were before it: the undo that was cut off got "
                        "that far.")
                return True, said + tail + _not_put_back(*notes, out)
            if out.left or out.unended:
                notes.append(out)
        m.update(filed=sorted(filed))
        later = [s for s in since if s.number != owed]
        if waits and any(s.number > covered and s.number not in asked for s in later):
            m.update(covered=max(s.number for s in later), turns=_turns_of(later))
            self._write_marker(m)
            r = self._read_redo()
            if r is not None and r.get("system"):
                # "redo" cancels the rollback that would take these back too, so what they learned comes back then.
                self._write_redo({**r, "also": [*(r.get("also") or []), *[list(t) for t in _turns_of(later)]]})
            return True, (f"Already undone: when you restart, system files go back to before “{m.get('what', '')}”, "
                          "and that takes back everything since too." + _not_put_back(*notes))
        self._write_marker(m)
        return None

    def _note_asked(self, marker: dict, current: int | None) -> str:
        """An undo asked for inside a turn: that turn's other changes are still to be taken back by a later undo,
        and only those, so a restore point of /home is taken now. A sentence for the line when none can be."""
        if current is None or self.files is None or not self.files.available:
            return ""
        if not self.files.mark(current):
            return " What this turn changes from here on cannot be undone: no restore point could be taken."
        marker["asked"] = sorted(set(marker.get("asked") or []) | {current})
        marker["filed"] = sorted(set(marker.get("filed") or []) - {current})
        self._write_marker(marker)
        return ""

    def _files_of(self, snap, starting=None) -> "homeundo.Outcome | None":
        """Put back the files of the turns that ran on restore point `snap`; None when files are not undone here.
        `starting` hears which restore points of home it is about to put back."""
        if self.files is None or not self.files.available:
            return None
        out = self.files.put_back(snap, starting=starting)
        out.turn = _snapshot_prompt(snap.description)
        return out

    # -- redo --

    # One level: "redo" takes back the last undo. The files it moved are put back where they are still as the undo
    # left them; the system only while the restart that would apply the undo has not happened.

    def _redo_record(self) -> Path:
        return paths.state_dir() / "redo.json"

    def _write_redo(self, record: dict) -> None:
        _write_whole(self._redo_record(), record)

    def _put_redo(self, record: dict | None) -> None:
        """The record as it was: nothing was done that it would have to know of."""
        if record is None:
            self._forget_redo()
        else:
            self._write_redo(record)

    def _read_redo(self) -> dict | None:
        try:
            r = json.loads(self._redo_record().read_text())
            int(r["snapshot"])
            return r
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _remember_redo(self, snap, was: dict | None, now: dict, out: "homeundo.Outcome | None", system: bool,
                       aside: str = "", prior: dict | None = None, cut: list | None = None):
        """What "redo" needs. `prior` is the record from before this undo began; `cut` the [pre, post] of restore
        points that are about to be put back, so that "redo" can reach the files if nothing more is ever written."""
        record = {"snapshot": int(now["snapshot"]), "system": system, "marker": was,
                  "what": _snapshot_prompt(snap.description), "turns": [list(t) for t in _turns_of([snap])],
                  "points": [snap.number], "files": out.redo_record() if out is not None else [], "aside": aside,
                  "t": time.time()}
        cut = [list(pair) for pair in [*(cut or []), *(out.cut if out is not None else [])]]
        if prior is not None and prior.get("turns") == record["turns"]:
            # Another go at the same turn: "redo" still takes back all of it.
            record["files"] = _union(prior.get("files") or [], record["files"])
            cut += [pair for pair in prior.get("cut") or [] if pair not in cut]
            record["points"] = sorted(set(record["points"]) | set(prior.get("points") or []))
            if prior.get("system") and not system:
                keys = ("snapshot", "system", "marker", "aside", "cancelled")
                record.update({key: prior[key] for key in keys if key in prior})
            for key in ("gone", "also"):
                if prior.get(key):
                    record[key] = prior[key]
        if cut:
            record["cut"] = cut
        self._write_redo(record)

    def _forget_redo(self) -> None:
        try:
            self._redo_record().unlink()
        except OSError:
            pass

    def can_redo(self) -> bool:
        return self._redo_record().exists()

    def note_gone(self, titles: list[str]) -> None:
        """The Autopilot items an undo stopped: "redo" does not start them again, and says so."""
        r = self._read_redo()
        if r is not None and titles:
            self._write_redo({**r, "gone": list(titles)})

    def redone_turns(self) -> list[tuple[int, float | None]]:
        """The turns that the last "redo" put back, and when each began."""
        return list(self._redone)

    def _redo(self, _a: Action) -> tuple[bool, str]:
        self.offer_redo = True      # one that did not all happen can be tried again
        r = self._read_redo()
        if r is None:
            return False, "Nothing to redo."
        snapshot, was = int(r["snapshot"]), r.get("marker")
        files, cut = list(r.get("files") or []), list(r.get("cut") or [])
        if self.files is None or not self.files.available:
            files, cut = [], []
        m = self._marker()
        here = m is not None and int(m["snapshot"]) == snapshot      # the marker is still this undo's
        waits = here and self._pending(m)
        cancel = bool(r.get("system") and not r.get("cancelled") and waits and self.snaps.available)
        # The rollback is called off, now or by a "redo" that was cut off after doing that.
        stopped = cancel or bool(r.get("system") and r.get("cancelled"))
        if not (stopped or files or cut):
            if not r.get("system"):
                return False, "Nothing to redo."
            self._forget_redo()
            return False, "The restart has already applied that undo, so there is nothing to redo."
        if cancel:
            self.snaps.cancel_rollback(str(r.get("aside") or ""))
            r = {**r, "cancelled": True}
            self._write_redo(r)
        if (stopped or not r.get("system")) and (here or m is None):
            if was:
                self._write_marker(was)
            else:
                self._undo_marker().unlink(missing_ok=True)
        # The marker is told before a file moves, so that a "redo" that is cut off leaves it true.
        told = None
        if (files or cut) and m is not None and not here:       # a way back wrote one that has the turn as put back
            filed, points = set(m.get("filed") or []), set(r.get("points") or [])
            if filed & points:
                told = {**m, "filed": sorted(filed - points)}
        elif (files or cut) and r.get("system") and not stopped and here:
            # The restart has applied that undo, so its system part stays; the next "undo" takes back the files.
            told = {**m, "owed": snapshot, "filed": sorted(set(m.get("filed") or []) - {snapshot})}
        if told is not None:
            self._write_marker(told)
        out = self.files.redo(files, cut=cut) if files or cut else None
        if told is not None and not (out.files or out.partly):
            self._write_marker(m)       # nothing came back, so there is nothing to take back again
        broke = _failed(out) or _busy(out)
        if broke:
            self._write_redo({**r, "system": bool(r.get("system")) and not stopped})   # "redo" tries again
        else:
            self._forget_redo()
        what = r.get("what", "")
        system = ""
        if r.get("system"):
            if not stopped:
                system = " The system stays as the undo left it."
            elif was and self._pending(was):
                system = f" The system still goes back to before “{was.get('what', '')}” when you restart."
            else:
                system = " Nothing changes at restart now."
        gone = [t for t in r.get("gone") or [] if isinstance(t, str)]
        if gone:
            system += f" Still gone from Autopilot: {', '.join(gone)}. Ask again to set {'it' if len(gone) == 1 else 'them'} up."
        if broke and not out.files:
            return False, f"Could not redo your files; say redo to try again.{system}" + _not_put_back(out)
        if out is not None and out.left and not out.files and not stopped:
            return False, f"Nothing was redone.{system}" + _not_put_back(out)
        turns = [*(r.get("turns") or []), *((r.get("also") or []) if stopped else [])]
        self._redone = [(t[0], t[1]) for t in turns if isinstance(t, list) and len(t) == 2]
        if out is not None and out.files:
            text = f"Redone: {_are(out.files, 'as', 'as')} “{what}” left {'it' if len(out.files) == 1 else 'them'}."
        else:
            text = f"Redone: “{what}” stays."
        again = " Say redo to try the rest again." if broke else ""
        return True, text + system + (_not_put_back(out) if out else "") + again

    def go_back_would_ask(self, snapshot: int, what: str, again: str, running: int | None = None) -> str | None:
        """What go_back would say first, changing nothing, else None."""
        _, text = self.go_back(snapshot, what, again, ask_only=True, running=running)
        return text if self.confirm_point is not None else None

    def go_back(self, snapshot: int, what: str = "", again: str = "Ask again to do it.",
                ask_only: bool = False, running: int | None = None) -> tuple[bool, str]:
        """Roll back to the restore point taken before one turn (the update's "Restart and go back", or the agent
        naming one), whatever has run since. The system changes at the next restart, as with undo;
        the files of the home folder are left (a later "undo" puts them back). What else that takes is said first,
        ending in `again`. Blocking."""
        self.confirm_point = None
        if not self.snaps.available:
            return False, "Undo is off here: this system keeps no restore points."
        if _ran_beside(_turn_snapshot()):
            return False, SHARED
        target = next((s for s in self.snaps.list(limit=200) if s.number == snapshot), None)
        if target is None:
            return False, "That restore point is gone, so there is nothing to go back to."
        what = what or _snapshot_prompt(target.description)
        current = _turn_snapshot()
        snaps = self.snaps.list(limit=200)
        ask, m = self._ask(), self._marker()
        lost = self._lost(target, snaps, m, {running, current} - {None})
        mine = snapshots.warned() | set((ask or {}).get("asked_in") or []) | ({current} if current else set())
        ran = [s for s in snaps
               if s.number > target.number and _snapshot_turn(s.description) is not None and s.number not in mine
               and (m is None or s.number < int(m["snapshot"]))]
        lost["ran"] = [_snapshot_prompt(s.description) for s in ran]
        lost["ran_ids"] = [s.number for s in ran]
        goes = _goes_too(lost)
        if (goes or lost["unended"]) and not self._told(ask, target, lost, current):
            said = _unended(what, goes) if lost["unended"] else f"Going back to before “{what}” also takes back {goes}."
            return self._warn(ask, target, lost, f"{said} {again}", current)
        if ask_only:
            return True, ""
        done = recovery.put_back_already(m, target.number)
        self.snaps.rollback(target.number)
        # "owed": this goes back the system only, and a later "undo" still reaches that turn's files.
        marker = {"snapshot": target.number, "what": what, "turns": _turns_of([target]), "boot": _boot_id(),
                  "t": time.time(), "owed": target.number}
        if done:
            marker["filed"] = done
        self._write_marker(marker)
        self._ask_path().unlink(missing_ok=True)
        self._forget_redo()     # it would put back the root before this, not the one before the last undo
        return True, f"Going back to before “{what}” when this computer restarts." + _and_the_rest(target, "go")

    # -- things that open in the details drawer --

    def details(self, argv: list[str], toggle: bool = False) -> str:
        """Run a terminal program in the details drawer (a foot window in special:details).
        With toggle, the same drawer already open closes instead: a second click on Details.
        "failed" when the program ended before its window showed, so nothing is on screen."""
        foot = shutil.which("foot")
        if foot is None:
            raise RuntimeError("foot is not installed")
        shows = [a for a in argv if a != "--follow"]   # following or not, it is the same turn
        if toggle and shows == self._drawer and self._drawer_open():
            self.close_details()
            return "hidden"
        self.close_details(hide=False)     # one is about to take its place
        # The viewers (watch, view, history, and a job's output: jobs.why) go away at any key, so a right-click must not
        # paste into them.
        viewer = argv and (Path(argv[0]).name == "bombadil" or argv[:2] == ["bash", "-c"])
        quiet = ["-o", "mouse-bindings.clipboard-paste=none"] if viewer else []
        proc = self._spawn([foot, f"--app-id={DETAILS_CLASS}", "--title=Details", *quiet, *argv], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self._drawer = shows
        if self.hypr.available and not self._focus_drawer(proc):
            self._drawer = None
            return "failed"
        return "shown"

    def _focus_drawer(self, proc, wait: float = 5.0) -> bool:
        """Slide the drawer in with the keyboard, so Esc (any key) closes it. Its window rule is
        silent, so the window never takes the keyboard by itself, and showing the workspace before
        the window maps opens it empty and leaves the keyboard where it was (the bar). So wait
        for the window, then focus it: that shows the drawer and moves keys and pointer into it.
        False when the drawer's program ended before its window showed (nothing was ever on screen)."""
        pid = getattr(proc, "pid", None)

        def gone() -> bool:   # closed meanwhile (Esc, a second click), or foot failed
            poll = getattr(proc, "poll", None)
            return poll is not None and poll() is not None

        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if gone():
                return False
            try:
                mapped = any(c.get("class") == DETAILS_CLASS and (pid is None or c.get("pid") == pid)
                             for c in self.hypr.clients())
            except (OSError, ValueError, RuntimeError):   # a busy compositor: ask again
                mapped = False
            if mapped:
                sel = f"pid:{pid}" if pid is not None else f"class:^({DETAILS_CLASS})$"
                self.hypr.dispatch(f'hl.dsp.focus({{ window = "{sel}" }})')
                return True
            time.sleep(0.05)
        if gone():
            return False
        # Still starting: show the drawer anyway; a click in it gives it the keyboard.
        self.hypr.dispatch('hl.dsp.focus({ workspace = "special:details" })')
        return True

    def _drawer_open(self) -> bool:
        """Is there a viewer in the drawer? (An installer put away behind it is not one: Details opens, not closes.)"""
        r = self._run(["pgrep", "-f", "--", f"--app-id={DETAILS_CLASS}"], capture_output=True, check=False)
        if getattr(r, "returncode", 1) != 0:
            return False
        table = procs.all_procs()
        drawers = _drawers(table)
        return not drawers or len(_installer_drawers(drawers, table)) < len(drawers)

    def close_details(self, hide: bool = True) -> bool:
        """Put the drawer away (Esc in the pill, a second click on Details). Hyprland hides a
        special workspace when its last window closes.

        The installer's drawer (the word "install" on the USB stick) is not closed, since that would end the
        install halfway: it runs on, and with `hide` the drawer is slid away over it. True when something was
        closed or put away."""
        self._drawer = None
        self.kept_install = False
        table = procs.all_procs()
        drawers = _drawers(table)
        held = _installer_drawers(drawers, table)
        if not held:
            # "--" first: the pattern itself starts with dashes.
            r = self._run(["pkill", "-f", "--", f"--app-id={DETAILS_CLASS}"], capture_output=True, check=False)
            return getattr(r, "returncode", 1) == 0
        others = [str(pid) for pid in drawers if pid not in held]
        if others:
            self._run(["kill", *others], capture_output=True, check=False)
        if hide:
            self.kept_install = self._hide_drawer()
        return bool(others) or self.kept_install

    def _hide_drawer(self) -> bool:
        """Slide the drawer away without closing what is in it. True when it was on the screen."""
        if not self.hypr.available:
            return False
        try:
            for m in json.loads(self.hypr.request("j/monitors")):
                if (m.get("specialWorkspace") or {}).get("name") != "special:details":
                    continue
                if not m.get("focused", True):      # toggle_special acts on the focused monitor
                    self.hypr.dispatch(f'hl.dsp.focus({{ monitor = "{m.get("name", "")}" }})')
                self.hypr.dispatch('hl.dsp.workspace.toggle_special("details")')
                return True
        except (OSError, RuntimeError, ValueError):
            pass
        return False

    # -- what a box in a picture names --

    def open_thing(self, kind: str, value: str) -> tuple[bool, str]:
        """Open what a picture's box names: a service or a package in the drawer, a folder or a text
        file in the drawer, any other file with its app, a page in the browser panel. `value` has been
        checked by cards.check_opens; nothing here runs a shell on it (it is an argument). The drawer
        shows it with `bombadil view` (Esc closes), and only "Showing" once its window was there."""
        bomb = _bombadil()
        if kind == "unit":
            return self._view(value, [bomb, "view", "--", "systemctl", "status", "--no-pager", "-l", "--", value])
        if kind == "package":
            return self._view(value, [bomb, "view", "--", "sh", "-c",
                                      'pacman -Qi -- "$1" 2>/dev/null || pacman -Si -- "$1" 2>&1', "sh", value])
        if kind == "url":
            try:
                browser.open_url(value, self.hypr)
            except RuntimeError as e:
                return False, f"Could not open the page: {e}."
            return True, "Opened the page in the browser."
        if kind == "path":
            path = Path(value).expanduser()
            name = path.name or str(path)
            if not path.exists():
                return False, f"{name} is not there."
            if path.is_dir():
                return self._view(name, [bomb, "view", "--", "ls", "-la", "-p", "--", str(path)])
            if _is_text(path):
                return self._view(name, [bomb, "view", "--file", str(path)])
            if shutil.which("xdg-open") is None:
                return False, f"Nothing here opens {name}."
            self._spawn(["xdg-open", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, start_new_session=True)
            return True, f"Opened {name}."
        return False, f"Nothing here opens a {kind}."

    def _view(self, what: str, argv: list[str]) -> tuple[bool, str]:
        if self.details(argv) == "failed":
            return False, f"Could not open {what}."
        return True, f"Showing {what}."

    def _history(self, _a: Action) -> tuple[bool, str]:
        self.details([_bombadil(), "history"])
        return True, "Opened the history."

    def _wifi(self, _a: Action) -> tuple[bool, str]:
        """The quick settings at Wi-Fi (agentd opens the card), unless no Wi-Fi here works: its list would be empty and
        say nothing of why, and this is where somebody with no network looks first."""
        state, why = self._part("wifi")
        if state not in ("", hardware.WORKS):
            return False, why
        if shutil.which("nmcli") is None:
            return False, "Wi-Fi settings need NetworkManager, which is not installed."
        return True, "Opened Wi-Fi."

    def wifi_terminal(self) -> tuple[bool, str]:
        """nmtui in the drawer, from the card's "Wi-Fi settings": a hidden network, a name and a password, a fixed
        address."""
        if shutil.which("nmtui") is None:
            return False, "Wi-Fi settings need NetworkManager, which is not installed."
        if self.details(["nmtui"]) == "failed":
            return False, "Wi-Fi settings did not open."
        return True, "Opened the Wi-Fi settings."

    # -- the quick settings: the words that only bring the card up --

    def _settings(self, _a: Action) -> tuple[bool, str]:
        return True, "Opened settings."

    def _display(self, _a: Action) -> tuple[bool, str]:
        return True, "Opened display settings."

    def _power_settings(self, a: Action) -> tuple[bool, str]:
        return self._battery(a)

    def _bluetooth(self, _a: Action) -> tuple[bool, str]:
        """The adapter first: bluetui with nothing to work with closes again with a message nobody gets to read."""
        state, why = self._part("bluetooth")
        if not state:
            return True, "This computer has no Bluetooth."
        if state != hardware.WORKS:
            return False, why
        if shutil.which("bluetui") is None:
            return False, "Bluetooth settings need bluetui, which is not installed."
        # --ascii: its icons are from a font the image does not have, and would show as empty boxes.
        if self.details(["bluetui", "--ascii"]) == "failed":
            return False, "Bluetooth did not open: its service is not running."
        return True, "Opened Bluetooth."

    def _part(self, key: str) -> tuple[str, str]:
        """One part of this computer as "this computer" has it: (its state, the sentence about it), the state "" when
        there is none. Without the names, which take a moment and are not in the sentence."""
        rows = hardware.probe(names=lambda _ask: {})
        mine = [r.state for r in rows if r.key == key]
        # The best of them: an adapter that is switched off can be switched on, whatever the chip inside lacks.
        state = next((s for s in (hardware.WORKS, hardware.LIMITED) if s in mine), mine[0] if mine else "")
        return state, hardware.about(rows, key)

    def _radio_on(self, a: Action) -> tuple[bool, str]:
        key, kind, argv = RADIO_ON[a.kind]
        # Nothing here moves a switch on the laptop, or makes up for a driver: then the answer is the sentence below.
        if self._part(key)[0] in (hardware.WORKS, hardware.LIMITED) and hardware.Machine().switched_off(kind) != "hard":
            if self._run(argv, capture_output=True, text=True, timeout=10, check=False,
                         stdin=subprocess.DEVNULL).returncode != 0:
                return False, f"{self.failed(a)}."
            until = time.monotonic() + RADIO_WAIT
            while self._part(key)[0] != hardware.WORKS and time.monotonic() < until:
                time.sleep(0.2)
        return getattr(self, f"_{key}")(a)      # what to connect to is the next question

    _wifi_on = _bluetooth_on = _radio_on

    def _password(self, _a: Action) -> tuple[bool, str]:
        """passwd for the account, in the drawer: a password is typed into the program that sets it and nowhere
        else, so it never passes the pill, the agent or a log. It asks for the old one when there is one."""
        if shutil.which("passwd") is None:
            return False, "Nothing here can set a password: passwd is not installed."
        notes = ["It opens the lock screen."]
        if _live():
            notes.append("On the USB stick it lasts until you restart; the installer asks for one of its own.")
        if _disk_locked():
            notes.append(DISK_PASSWORD)
        if self.details(["sh", "-c", _PASSWD, "sh", "This is the password of your account. " + " ".join(notes),
                         "Your password is set. The word lock locks the screen."]) == "failed":
            return False, "The password did not open."
        return True, "Opened the password." + (f" {DISK_PASSWORD}" if _disk_locked() else "")

    def _install(self, _a: Action) -> tuple[bool, str]:
        """On the USB stick: the installer, in the terminal drawer, asking its own questions. One at a time: a
        second one would work on the same disk, so the word brings back the one that runs. That one may have no
        window any more (it was closed): `sudo bombadil-install` shows it again from its own session."""
        if not _live():
            return False, "Bombadil is already installed on this computer."
        table = procs.all_procs()
        held = _installer_drawers(_drawers(table), table)
        if held:
            if self.hypr.available:
                try:
                    self.hypr.dispatch(f'hl.dsp.focus({{ window = "pid:{min(held)}" }})')   # it shows the drawer
                except (OSError, RuntimeError, ValueError):
                    return False, "The installer is already running, and I could not bring it up."
            return True, "The installer is already open."
        running = {p.pid for p in procs.system_installers(table)}
        closed = procs.in_install_session(running, table)
        if running and not closed:
            return False, "An install is already running, so I have not started another."
        self.details(list(INSTALL_ARGV))
        return True, "Opened the installer again." if closed else "Opened the installer."

    def _remote(self, _a: Action) -> tuple[bool, str]:
        """Remote control: a Claude Code session on this computer that claude.ai/code steers (bombadil remote)."""
        return remote.start()

    def _remotestatus(self, _a: Action) -> tuple[bool, str]:
        return remote.summary()

    def _remotestop(self, _a: Action) -> tuple[bool, str]:
        dev_ = getattr(self, "dev", None)
        return remote.stop(ended=len(remote.own(dev_.served())) if dev_ is not None else 0)

    # -- one-line readouts (cards with controls come later) --

    def _battery(self, _a: Action) -> tuple[bool, str]:
        bats = _batteries()
        profile = POWER_TITLES.get(self._power_profile(), "")
        set_to = f" The power is set to {profile}." if profile else ""
        if not bats:
            return True, f"No battery: this computer runs on mains power.{set_to}"
        cap = _read(bats[0] / "capacity")
        status = _read(bats[0] / "status").lower()
        if len(bats) > 1:       # two batteries are one to the person: how full they are together, and what goes on
            now, full = _charge(bats)[:2]
            cap = str(round(100 * now / full)) if full else cap
            busy = [s for b in bats if (s := _read(b / "status").lower()) in ("charging", "discharging")]
            status = busy[0] if busy else status
        extra = {"charging": ", charging", "full": ", full", "not charging": ", plugged in"}.get(status, "")
        left = _time_left(bats, status)
        return True, f"Battery {cap}%{extra}{f', {left}' if left else ''}.{set_to}"

    def _power_profile(self) -> str:
        """What power-profiles-daemon is set to ("balanced"), or "" without it."""
        if shutil.which("powerprofilesctl") is None:
            return ""
        try:
            r = self._run(["powerprofilesctl", "get"], capture_output=True, text=True, timeout=2, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return (r.stdout or "").strip() if r.returncode == 0 else ""

    def _power(self, a: Action) -> tuple[bool, str]:
        profile = POWER_PROFILES[a.kind]
        if shutil.which("powerprofilesctl") is None:
            return False, "Power settings need power-profiles-daemon, which is not installed."
        r = self._run(["powerprofilesctl", "set", profile], capture_output=True, text=True, timeout=5, check=False)
        if r.returncode != 0:
            # It takes only the profiles this computer has, and says which those are: "(choose from 'balanced', ...)".
            offered = re.search(r"choose from ([^)]*)\)", r.stderr or "")
            if offered and offered.group(1).strip():
                return False, f"This computer has no {POWER_TITLES[profile]} setting."
            return False, f"{self.failed(a)}: power-profiles-daemon does not answer."
        return True, f"The power is set to {POWER_TITLES[profile]}."

    _power_saver = _power_balanced = _power_full = _power

    def _brightness(self, _a: Action) -> tuple[bool, str]:
        light = _backlight()
        if light is None:
            return True, "This screen has no brightness control here."
        return True, f"Brightness {_brightness_of(*light)}%."

    def _brighten(self, a: Action) -> tuple[bool, str]:
        light = _backlight()
        if light is None:
            return False, "This screen has no brightness control here."
        if shutil.which("brightnessctl") is None:
            return False, "Changing the brightness needs brightnessctl, which is not installed."
        way = "+" if a.kind == "brightness_up" else "-"
        # As the brightness keys do it (bombadil-key): the screen's light only and never a keyboard's, in steps that
        # look even to the eye (-e4), and never below a hundredth, which on many panels is no light at all.
        r = self._run(["brightnessctl", "-q", "-c", "backlight", "-d", light[0].name, "-e4", f"-n{_darkest(light[1])}",
                       "set", f"{BRIGHTNESS_STEP}{way}"], capture_output=True, text=True, timeout=3, check=False)
        if r.returncode != 0:
            return False, f"{self.failed(a)}."
        return self._brightness(a)

    _brightness_up = _brightness_down = _brighten

    def _sound(self, _a: Action) -> tuple[bool, str]:
        if shutil.which("wpctl") is None:
            return False, "Sound settings need PipeWire, which is not running."
        r = self._run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True,
                      timeout=3, check=False)
        m = re.search(r"Volume:\s*([\d.]+)", r.stdout or "")
        if not m:
            return False, "No sound output found."
        muted = ", muted" if "MUTED" in r.stdout else ""
        return True, f"Volume {round(float(m.group(1)) * 100)}%{muted}."

    def _volume(self, args: list[str], a: Action) -> tuple[bool, str]:
        if shutil.which("wpctl") is None:
            return False, "Sound settings need PipeWire, which is not running."
        # Never past 100%: the level where it stops sounding clean.
        r = self._run(["wpctl", *args], capture_output=True, text=True, timeout=3, check=False)
        if r.returncode != 0:
            return False, f"{self.failed(a)}: no sound output found."
        return self._sound(a)

    def _volume_up(self, a: Action) -> tuple[bool, str]:
        return self._volume(["set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{VOLUME_STEP}+"], a)

    def _volume_down(self, a: Action) -> tuple[bool, str]:
        return self._volume(["set-volume", "@DEFAULT_AUDIO_SINK@", f"{VOLUME_STEP}-"], a)

    def _mute(self, a: Action) -> tuple[bool, str]:
        return self._volume(["set-mute", "@DEFAULT_AUDIO_SINK@", "1"], a)

    def _unmute(self, a: Action) -> tuple[bool, str]:
        return self._volume(["set-mute", "@DEFAULT_AUDIO_SINK@", "0"], a)

    # -- the session --

    def _lock(self, _a: Action) -> tuple[bool, str]:
        """bombadil-lock does it, and knows when not to: a screen that is locked with no password cannot be opened."""
        r = self._tool("bombadil-lock", timeout=20)
        if r is None:
            return False, "Nothing can lock the screen yet: bombadil-lock is not installed."
        if r.returncode != 0:       # it says why: no password yet (3), no hyprlock (4), ...
            return False, _first_line(r) or "The screen is not locked."
        return True, "Locked."

    def _sleep(self, _a: Action) -> tuple[bool, str]:
        """Now, whatever works (the person asked). bombadil-sleep locks the screen on the way."""
        r = self._tool("bombadil-sleep", timeout=150)   # (its own waits add up to less, so it is the one that says why not)
        if r is None:
            return False, "This computer cannot sleep yet: bombadil-sleep is not installed."
        if r.returncode != 0:
            return False, _first_line(r) or "This computer did not go to sleep."
        return True, "Going to sleep."

    def _tool(self, name: str, timeout: float):
        """Run one of Bombadil's own commands; None when it is not on this system."""
        try:
            return self._run([name], capture_output=True, text=True, timeout=timeout, check=False,
                             stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            return None

    def _restart(self, _a: Action) -> tuple[bool, str]:
        self._run(["systemctl", "reboot"], capture_output=True, check=True, timeout=10)
        return True, "Restarting."

    def restart_bombadil(self) -> tuple[bool, str]:
        """The services that run Bombadil's own code start again, after an update that changed only what they read.
        Not the computer: coding sessions, remote control and what is open keep running. Blocking."""
        system = ("bombadil-connect", "bombadil-brain-watch")
        user = ("bombadil-brain", "bombadil-browserd", "bombadil-mail", "bombadil-idle", "bombadil-probe",
                "bombadil-shell", "bombadil-agentd")     # (agentd last: it is what runs this)
        try:
            for argv in (["sudo", "-n", "systemctl", "--no-block", "try-restart", *(f"{u}.service" for u in system)],
                         ["systemctl", "--user", "--no-block", "try-restart", *(f"{u}.service" for u in user)]):
                self._run(argv, capture_output=True, check=True, timeout=20)
        except (OSError, subprocess.SubprocessError) as e:
            return False, f"Could not restart Bombadil: {_reason(e)}."
        return True, "Restarting Bombadil."

    def _shutdown(self, _a: Action) -> tuple[bool, str]:
        self._run(["systemctl", "poweroff"], capture_output=True, check=True, timeout=10)
        return True, "Shutting down."


def _first_line(r) -> str:
    """What a command of ours said, as a sentence for the line."""
    return next((" ".join(line.split()) for line in str(r.stdout or r.stderr or "").splitlines() if line.strip()), "")


# -- the battery and the screen's light, from /sys --

def _sys(cls: str) -> list[Path]:
    root = Path(os.environ.get("BOMBADIL_SYS") or "/sys")
    return sorted((root / "class" / cls).glob("*"))


def _number(path: Path) -> int:
    text = _read(path)
    return int(text) if re.fullmatch(r"-?\d+", text) else 0


def _batteries() -> list[Path]:
    """The computer's own: a wireless mouse has one too, and says so in its scope."""
    return [p for p in _sys("power_supply") if _read(p / "type") == "Battery" and _read(p / "scope") != "Device"
            and _read(p / "present") != "0"]        # (most are called BAT0, some laptops have a CMB1)


def _charge(bats: list[Path]) -> tuple[int, int, int]:
    """(now, full, rate) over all of them: in energy, or in charge for a battery that counts that way."""
    for what, rate in (("energy", "power_now"), ("charge", "current_now")):
        if all((b / f"{what}_now").exists() and (b / f"{what}_full").exists() for b in bats):
            return (sum(_number(b / f"{what}_now") for b in bats), sum(_number(b / f"{what}_full") for b in bats),
                    sum(abs(_number(b / rate)) for b in bats))
    return 0, 0, 0


def _time_left(bats: list[Path], status: str) -> str:
    """"about 3 h 20 min left", "full in about 45 min", or "" when it cannot be told: just plugged in or out, a
    battery that gives no rate, a figure nobody would believe."""
    now, full, rate = _charge(bats)
    if rate <= 0 or status not in ("charging", "discharging"):
        return ""
    minutes = round(60 * (now if status == "discharging" else full - now) / rate / 5) * 5    # it is no better than that
    if not 5 <= minutes <= 24 * 60:
        return ""
    hours, rest = divmod(minutes, 60)
    said = " ".join(x for x in (f"{hours} h" if hours else "", f"{rest} min" if rest else "") if x)
    return f"about {said} left" if status == "discharging" else f"full in about {said}"


def _backlight() -> tuple[Path, int] | None:
    """The screen's own light and its highest value. Of several the kernel says to take the firmware's, then the
    platform's, then a raw one, and of two raw ones it is the one whose screen is on (as bombadil-key)."""
    best, rank = None, 0
    for light in _sys("backlight"):
        most = _number(light / "max_brightness")
        kind = _read(light / "type")
        mine = {"firmware": 4, "platform": 3}.get(kind, 2 if _read(light / "device/enabled") == "enabled" else 1)
        if most > 0 and mine > rank:
            best, rank = (light, most), mine
    return best


def _darkest(most: int) -> int:
    return max(1, most // 100)


def _brightness_of(light: Path, most: int) -> int:
    """How bright it is, 1 to 100, by the measure the brightness keys show: even steps to the eye, from the darkest a
    key goes to."""
    def seen(value: int) -> int:        # in thousandths, rounded up, as there: the two must say the same number
        return math.ceil(1000 * (max(0, value) / most) ** 0.25 - 1e-9)

    dark = seen(_darkest(most))
    return max(1, (seen(_number(light / "brightness")) - dark) * 100 // (1000 - dark)) if dark < 1000 else 100


def _disk_locked() -> bool:
    """Is the disk encrypted? The installer wrote it down."""
    try:
        return json.loads(paths.install_record().read_text()).get("encrypted") is True
    except (OSError, ValueError, AttributeError):
        return False


def _down(e: Exception) -> str:
    """Why the brain did not answer: it is not there, or it is busy (the first index)."""
    if isinstance(e.__cause__, TimeoutError) or getattr(e, "detail", "") == "timed out":
        return "The brain did not answer in time."
    return "The brain is not running yet."


def _said(answer) -> str:
    """The brain's sentence, from an answer or an error, as one line."""
    if isinstance(answer, dict):
        answer = answer.get("text") or answer.get("line") or answer.get("why") or ""
    return " ".join(str(answer or "").split())


def _shown_title(shown) -> str:
    """The name of what the Brain opened on, from the brain's answer to "show"."""
    if not isinstance(shown, dict):
        return ""
    thing = shown.get("thing") if isinstance(shown.get("thing"), dict) else {}
    title = " ".join(str(shown.get("title") or thing.get("title") or "").split())
    return title if len(title) <= 60 else title[:59].rstrip() + "…"


def _is_text(path: Path) -> bool:
    """Plain text, going by its first few KB: no NUL byte, and it decodes."""
    try:
        with path.open("rb") as f:
            head = f.read(4096)
    except OSError:
        return False
    if b"\0" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as e:
        return e.start >= len(head) - 3   # a character cut by the 4 KB edge is still text
    return True


def _boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def ask_mail_to_show(**show) -> None:
    """Ask the service to show a view ("all" unless told) or a mail, and so any Mail window that is listening.
    Raises what the client raises. `"id": null` says there is no mail to show: without it the client numbers
    the request in the same field, which on this op is a mail's id, and the service refuses a number."""
    mail_client.request("show", timeout=MAIL_SHOW_SECONDS, **{"id": None, **(show or {"view": "all"})})


def _reason(e: Exception) -> str:
    """Why an action failed, in one line: what the command said, not how Python saw it."""
    if isinstance(e, subprocess.CalledProcessError):
        said = e.stderr or e.output or ""
        if isinstance(said, bytes):
            said = said.decode(errors="replace")
        lines = [line.strip() for line in str(said).splitlines() if line.strip()]
        return lines[-1][:200] if lines else f"{PurePosixPath(str(e.cmd[0] if e.cmd else '')).name or 'it'} failed"
    if isinstance(e, subprocess.TimeoutExpired):
        return "it did not answer in time"
    return " ".join(str(e).split())[:200] or type(e).__name__


def _bombadil() -> str:
    local = Path(__file__).resolve().parents[2] / "bin" / "bombadil"
    return str(local) if local.exists() else (shutil.which("bombadil") or "bombadil")


def _placement():
    """The app kit's placement module (drawers per app) once it is on this branch; else None."""
    try:
        from .appkit import placement  # type: ignore[attr-defined]
    except ImportError:
        return None
    return placement


def _app_running(name: str) -> bool:
    r = subprocess.run(["pgrep", "-f", f"bombadil-app run {name}$"], capture_output=True, check=False)
    return r.returncode == 0
