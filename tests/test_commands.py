"""The card "What you can type" and `bombadil commands` (commands.py): every word the pill answers is on it, and every
line of it does what it says on the computer it is shown on."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

from bombadil import apps, cards, commands, dev, launcher
from bombadil.loop import words as wordbook

ROOT = Path(__file__).resolve().parents[1]

# The launcher's tables of words, each with what one of its entries does when it is typed. `say` writes the line a
# person types for a word of the table. A new table fails the test below until it is put here, and then its words have
# to be on the card (commands.GROUPS).
TABLES = {
    "PANEL_WORDS": lambda name, word: word,
    "WIDGET_WORDS": lambda name, word: f"show {word}",
    "CORE_COMMANDS": lambda name, word: word,
    "MODEL_WORDS": lambda name, word: word,
    "EFFORT_WORDS": lambda name, word: word,
    "MODEL_CARD_WORDS": lambda name, word: word,
    "BRAIN_COMMANDS": lambda name, word: word,
    "TIPS_COMMANDS": lambda name, word: word,
    "AUTOPILOT_COMMANDS": lambda name, word: word,
    "HOLDING_COMMANDS": lambda name, word: word,
    "MEMORY_COMMANDS": lambda name, word: word,
    "HOLD_WORDS": lambda name, word: word,
    "PROVIDER_WORDS": lambda name, word: f"use {word}",
    "REST_TARGETS": lambda name, word: f"pause {word}",
    "COMMANDS_WORDS": lambda name, word: word,
    "UTILITY_COMMANDS": lambda name, word: word,
    "UPDATE_WORDS": lambda name, word: word,
    "MAIL_WORDS": lambda name, word: word,
    "CONNECT_VIEWS": lambda name, word: word,
    "CALENDAR_WORDS": lambda name, word: f"connect {word}",
    "PICTURE_PHRASES": lambda name, word: word,
    "PART_WORDS": lambda name, word: f"will my {word} work",
    "WIDGET_QUESTIONS": lambda name, word: word,
    "RUNNING_WORDS": lambda name, word: word,
}
# Words that are not in a table of that shape.
OTHER_WORDS = ("why", "sign in", "noticed", "note", "note: milk", "close terminals", "close terminal 2",
               "close window", "sessions", "claude acme", "shell acme reviewer", "acme", "end claude acme",
               "connect linear", "resume ai", "what does bombadil-agentd need")


class Sessions(commands._Projects):
    """A made-up set of coding sessions: the folder acme."""


def covered() -> set[tuple[str, str]]:
    return {pair for _, lines in commands.GROUPS for line in lines for pair in line.covers}


def test_every_table_of_words_is_accounted_for():
    found = {name for name, value in vars(launcher).items()
             if name.isupper() and isinstance(value, dict) and value
             and all(isinstance(v, list) for v in value.values())}
    assert found == set(TABLES), "a new table of words: put it in TABLES and give its words a line in commands.py"


def test_every_word_the_pill_answers_is_on_the_card(home, monkeypatch):
    monkeypatch.setattr(launcher.sysmap, "find_unit", lambda name: f"{name}.service")
    typed = [say(name, word) for table, say in TABLES.items() for name, words in getattr(launcher, table).items()
             for word in words] + list(OTHER_WORDS)
    missing, nothing = [], []
    for text in typed:
        found = launcher.match(text, [], Sessions(), busy=True)
        if found is None:
            nothing.append(text)
        elif commands.key(found) not in covered():
            missing.append((text, commands.key(found)))
    assert not missing
    # Words a table holds and the launcher does not answer in this form ("will my wifi work" is the part's form).
    assert not nothing


def test_every_verb_and_every_kind_of_session_is_on_the_card(home):
    """The words that are not in a table: what can be done to a thing in Autopilot by its name, what can be done with a
    desk card, and the tools a coding session starts with."""
    kept = [("routine-nightly", "nightly backup")]
    typed = [f"{verb} nightly backup" for verbs, _, _ in launcher.KEPT_VERBS for verb in verbs]
    typed += [f"{verbs[0]} machine" for verbs, _ in launcher.WIDGET_VERBS] + [f"{tool} acme" for tool in dev.TOOLS]
    for text in typed:
        found = launcher.match(text, [], Sessions(), kept=kept)
        assert found is not None and commands.key(found) in covered(), (text, found)


def test_on_a_computer_with_nothing_on_it_every_line_can_be_pressed(home):
    rows = [r for _, group in commands.groups([], dev.Dev(), live=True) for r in group]
    assert [r["say"] for r in rows if not r["terminal"] and not r["fill"]] == []
    assert {"running", "remote", "remote status", "remote stop", "install"} <= {r["say"] for r in rows}


def test_what_a_row_puts_in_the_pill_is_what_the_line_says(home, monkeypatch):
    by_say = {line.say: line for _, lines in commands.GROUPS for line in lines}
    for _, group in commands.groups([], dev.Dev(), live=True):
        for row in group:
            if row["terminal"] or row["say"] not in by_say:
                continue
            line, fill = by_say[row["say"]], row["fill"]
            if fill.endswith(" "):
                continue          # a stem: the person finishes it ("connect ", "note: ")
            found = launcher.match(fill, [], dev.Dev(), busy=True)
            assert found is not None and commands.key(found) in line.covers, (row["say"], fill, found)


def test_the_stick_and_an_installed_computer_each_show_only_what_they_can_do(home):
    for live, shown, not_shown in (
            (False, {"undo", "redo", "update", "updates", "recovery key", "new recovery key"}, {"install"}),
            (True, {"install"}, {"undo", "redo", "update", "updates", "recovery key", "new recovery key"})):
        says = {r["say"] for _, group in commands.groups([], dev.Dev(), live=live) for r in group}
        assert shown <= says and not says & not_shown, live


def test_the_terminals_own_commands_are_shown_and_never_pressed(home):
    title, rows = commands.groups([], dev.Dev())[-1]
    assert title == commands.TERMINAL_GROUP
    usage = (ROOT / "bin/bombadil").read_text().split('"""')[1]
    for row in rows:
        assert row["terminal"] and row["fill"] == ""
        first = row["say"].split()
        assert len(first) == 1 or f"bombadil {first[1]}" in usage, row["say"]
        # Typed in the pill it is not this: it goes to the agent, unless the launcher has it under another spelling.
        assert row["say"] == "bombadil commands" or launcher.match(row["say"], [], dev.Dev()) is None, row["say"]


def test_every_spelling_from_the_terminal_is_a_terminal_command_and_runs_the_word(home):
    usage = (ROOT / "bin/bombadil").read_text().split('"""')[1]
    for typed, word in launcher.TERMINAL_SPELLINGS.items():
        assert f"bombadil {typed.split()[0]}" in usage, typed
        assert launcher.match(f"bombadil {typed}", [], dev.Dev()) == launcher.match(word, [], dev.Dev()), typed


def test_a_word_that_something_of_yours_has_taken_is_said(home):
    apps.create("Sound", "import QtQuick\nItem {}\n")
    rows = [r for _, group in commands.groups(dev_names=dev.Dev()) for r in group if r["say"] == "sound"]
    assert [(r["does"], r["fill"]) for r in rows] == [(commands.TAKEN, ""), ("Opens it", "sound")]
    shown = cards.accept(commands.card(dev_names=dev.Dev())[0])[0]
    assert [(r["state"], r["opens"] is None) for r in shown["rows"] if r["title"] == "sound"] \
        == [("gone", True), ("ok", False)]


def test_another_spelling_is_offered_when_a_folder_has_the_word(home):
    (home / "Projects" / "version").mkdir(parents=True)
    rows = [r for _, group in commands.groups([], dev.Dev()) for r in group]
    assert any(r["say"] == "what version" and r["fill"] == "what version" for r in rows)
    assert [r["does"] for r in rows if r["say"] == "version"] == ["Its session, or how to start one"]   # the folder


def test_the_word_remote_stays_bombadils_with_its_folder_there(home):
    """Remote control runs in ~/Projects/remote, which it makes itself: the folder never takes the word."""
    (home / "Projects" / "remote").mkdir(parents=True)
    rows = [r for _, group in commands.groups([], dev.Dev()) for r in group]
    assert [(r["does"], r["fill"]) for r in rows if r["say"] == "remote"] == [("Turns remote control on", "remote")]
    assert launcher.match("bombadil remote", [], dev.Dev()).kind == "remote"


def test_a_row_of_your_own_opens_that_very_thing_or_says_it_cannot(home):
    """An app and a folder of one name, or an app called like a command to another: a row never opens something else."""
    for title in ("Tickets", "Call", "Close Call"):
        apps.create(title, "import QtQuick\nItem {}\n")
    (home / "Projects" / "tickets").mkdir(parents=True)
    found = dict(commands.groups(dev_names=dev.Dev()))
    for group in ("Your apps", "Your projects"):
        for row in found[group]:
            if row["fill"]:
                action = launcher.match(row["fill"], dev_names=dev.Dev())
                assert action.verb == "open" and action.kind == ("app" if group == "Your apps" else "project"), row
    said = {r["say"]: (r["does"], r["fill"]) for r in found["Your apps"]}
    assert said["tickets"] == (commands.TAKEN_YOURS, "")        # the folder of that name is what opens
    assert said["call"] == ("Opens it", "call")
    assert [r["fill"] for r in found["Your projects"]] == ["tickets"]


def test_a_word_bombadil_made_is_on_the_card_while_it_opens_something(home):
    apps.create("Passwords", "import QtQuick\nItem {}\n")
    for phrase, kind, name in (("my keys", "app", "passwords"), ("the site", "panel", "browser"),
                               ("old ledger", "app", "ledger")):       # no such app: it opens nothing
        wordbook.add(phrase, {"kind": kind, "name": name}, known=lambda _p: "")
    found = dict(commands.groups(dev_names=dev.Dev(), live=False))
    assert found["Your words"] == [
        {"say": "my keys", "does": "Opens Passwords", "fill": "my keys", "terminal": False},
        {"say": "the site", "does": "Opens the browser", "fill": "the site", "terminal": False}]
    wordbook.put_away("my keys")
    wordbook.remove("the site")
    assert "Your words" not in dict(commands.groups(dev_names=dev.Dev(), live=False))


def test_an_app_named_like_a_command_is_offered_with_open(home):
    apps.create("Sleep", "import QtQuick\nItem {}\n")
    rows = dict(commands.groups(dev_names=dev.Dev(), live=False))["Your apps"]
    assert [(r["does"], r["fill"]) for r in rows if r["say"] == "open sleep"] == [("Opens it", "open sleep")]
    action = launcher.match("open sleep", dev_names=dev.Dev())
    assert (action.kind, action.verb, action.target) == ("app", "open", "sleep")


def test_two_projects_with_a_session_of_one_name_each_get_their_own_row(home):
    d = dev.Dev()
    for project in ("acme", "my-site"):
        (home / "Projects" / project).mkdir(parents=True)
        d.sessions[f"{project}/reviewer"] = dev.Session(project=project, role="reviewer", tool="claude",
                                                        folder=str(home / "Projects" / project))
    rows = dict(commands.groups([], d, live=False))["Your projects"]
    assert [r for r in rows if r["does"] != "Its session, or how to start one"] == [
        {"say": f"reviewer on {project}", "does": "Brings it back", "fill": f"reviewer on {project}",
         "terminal": False} for project in ("acme", "my-site")]
    for project in ("acme", "my-site"):
        assert launcher.match(f"reviewer on {project}", [], d).target == f"{project}/reviewer"


def test_why_can_be_pressed_only_while_a_task_runs(home):
    for busy, fill in ((True, "why"), (False, "")):
        rows = [r for _, group in commands.groups([], dev.Dev(), busy=busy) for r in group if r["say"] == "why"]
        assert [(r["fill"], r["does"]) for r in rows] == [(fill, "Why this step, while a task runs")]
        shown = cards.accept(commands.card([], dev.Dev(), busy=busy)[0])[0]
        assert [r["state"] for r in shown["rows"] if r["title"] == "why"] == ["ok" if busy else "gone"]


def test_a_long_list_of_apps_is_cut_and_the_rest_still_shows(home, monkeypatch):
    many = [apps.App(f"thing-{i}", home, f"Thing {i}") for i in range(commands.MAX_YOURS + 70)]
    shown = dict(commands.groups(many, None, live=False))
    assert len(shown["Your apps"]) == commands.MAX_YOURS + 1
    assert shown["Your apps"][-1] == {"say": "…", "does": "And 70 more: type a name.", "fill": "", "terminal": False}
    assert commands.TERMINAL_GROUP in shown and "Help" in shown


def test_the_fullest_card_there_can_be_still_fits(home, monkeypatch):
    """Past the cap the bar would refuse the whole card, so every group full must stay under it."""
    many = [apps.App(f"thing-{i}", home, f"Thing {i}") for i in range(commands.MAX_YOURS + 1)]
    for i in range(commands.MAX_YOURS + 1):
        (home / "Projects" / f"site{i}").mkdir(parents=True)
    monkeypatch.setattr(commands, "_made", lambda *_a: [(f"word {i}", "Thing 0") for i in range(commands.MAX_YOURS + 1)])
    for live in (True, False):
        card, _ = commands.card(many, dev.Dev(), live=live)
        found = dict(commands.groups(many, dev.Dev(), live=live))
        assert [len(found[title]) for title in ("Your words", "Your apps", "Your projects")] \
            == [commands.MAX_YOURS + 1] * 3
        shown, errors = cards.accept(card)
        assert errors == [] and len(shown["rows"]) == len(card["rows"])


def test_the_card_is_one_the_bar_accepts(home):
    apps.create("Passwords", "import QtQuick\nItem {}\n")
    (home / "Projects" / "acme").mkdir(parents=True)
    card, fills = commands.card(dev_names=dev.Dev(), live=True)
    shown, errors = cards.accept(card)
    assert errors == [] and shown is not None
    assert shown["id"] == "commands" and shown["layout"] == "words" and shown["via"] == "This computer"
    assert shown["title"] == "What you can type" and shown["foot"] == commands.FOOT
    for row in shown["rows"]:
        assert row["section"] and row["title"] and row["sub"]
        assert (row["opens"] is not None) == (row["id"] in fills)
    titles = list(dict.fromkeys(r["section"] for r in shown["rows"]))
    assert titles[0] == "See what is going on" and titles[-3:] == ["Your projects", "Help", commands.TERMINAL_GROUP]
    assert [r["state"] for r in shown["rows"] if r["section"] == commands.TERMINAL_GROUP] \
        == ["ok"] * len(commands.TERMINAL)


def test_no_line_starts_with_a_bang(home):
    """A "!" line takes a restore point and becomes what `undo` takes back, so a card that is for reading never puts
    one in the pill."""
    assert not any(r["fill"].startswith("!") for _, group in commands.groups([], dev.Dev()) for r in group)


def test_one_odd_app_title_does_not_spoil_the_list_in_a_terminal(home, monkeypatch):
    title = "Household shopping list and pantry inventory with reminders\nfor the week\x1b[31m"
    monkeypatch.setattr(launcher, "known_apps", lambda: [apps.App("pantry", home, title)])
    lines = commands.text(None, dev.Dev(), live=False).split("\n")
    running = next(line for line in lines if line.startswith("  running "))
    assert running.index("Windows") == 2 + commands.SAY_WIDTH + 2
    mine = next(line for line in lines if line.startswith("  household"))
    assert mine.endswith("for the week[31m  Opens it") and "\x1b" not in mine


def test_the_text_for_a_terminal(home):
    text = commands.text([], dev.Dev(), live=False)
    assert text.startswith("Except for the last group, type these in the pill and press Enter.")
    assert "  remote status" in text and "In a terminal only" in text and "bombadil remote url" in text


def test_bombadil_commands_prints_it_with_no_daemon(home):
    done = subprocess.run([sys.executable, str(ROOT / "bin/bombadil"), "commands"], capture_output=True, text=True,
                          timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    assert "What waits, and what is stuck" in done.stdout and "bombadil doctor" in done.stdout


# -- through agentd ---------------------------------------------------------------------------------------------------

async def _agentd(monkeypatch):
    from test_agentd import _ready

    from bombadil import agentd, providers

    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server = asyncio.create_task(d.serve())
    await _ready(d)
    reader, writer = await asyncio.open_unix_connection(str(d.socket_path), limit=1 << 24)
    return d, server, reader, writer


async def _say(writer, **msg):
    writer.write(json.dumps(msg).encode() + b"\n")
    await writer.drain()


async def _until(reader, wanted):
    while True:
        msg = json.loads(await asyncio.wait_for(reader.readline(), 5))
        if wanted(msg):
            return msg


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", [{"type": "prompt", "text": "?"}, {"type": "prompt", "text": "commands"},
                                   {"type": "commands"}])
async def test_asking_shows_the_card_with_no_turn(home, monkeypatch, asked):
    d, server, r, w = await _agentd(monkeypatch)
    await _say(w, **asked)
    card = (await _until(r, lambda m: m["type"] == "card"))["card"]
    assert card["id"] == "commands" and card["layout"] == "words"
    assert any(row["title"] == "running" for row in card["rows"])
    # Nothing is running, so "why" would be a question for the AI: the row is not to be pressed.
    assert [row["opens"] for row in card["rows"] if row["title"] == "why"] == [None]
    if asked["type"] == "prompt":
        line = await _until(r, lambda m: m.get("action") == "commands" and m.get("phase") == "done")
        assert line["text"] == "Here is what you can type."
    assert not d.running
    server.cancel()


@pytest.mark.asyncio
async def test_a_row_puts_its_words_in_the_pill_and_runs_nothing(home, monkeypatch):
    d, server, r, w = await _agentd(monkeypatch)
    ran = []
    monkeypatch.setattr(d.launcher, "run", lambda action: ran.append(action) or (True, ""))
    await _say(w, type="commands")
    card = (await _until(r, lambda m: m["type"] == "card"))["card"]
    ids = {row["title"]: row["id"] for row in card["rows"]}
    for title, words in (("restart", "restart"), ("connect …", "connect "), ("how’s the machine", "how's the machine")):
        await _say(w, type="card_action", card="commands", row=ids[title], action="open")
        summon = await _until(r, lambda m: m["type"] == "summon")
        assert summon["text"] == words
    assert ran == []
    # A row that cannot be pressed, and one that is not there, say nothing.
    for row in (ids["bombadil doctor"], "c999", None):
        await _say(w, type="card_action", card="commands", row=row, action="open")
    await _say(w, type="commands")
    assert (await _until(r, lambda m: m["type"] in ("summon", "card")))["type"] == "card"
    server.cancel()


@pytest.mark.asyncio
async def test_an_app_called_why_is_put_in_the_pill_with_no_task_running(home, monkeypatch):
    """The same words as the row about a task's step, and here they open an app."""
    apps.create("Why", "import QtQuick\nItem {}\n")
    d, server, r, w = await _agentd(monkeypatch)
    await _say(w, type="commands")
    card = (await _until(r, lambda m: m["type"] == "card"))["card"]
    row = next(row for row in card["rows"] if row["section"] == "Your apps")
    await _say(w, type="card_action", card="commands", row=row["id"], action="open")
    again = await _until(r, lambda m: m["type"] in ("summon", "card"))
    assert again["type"] == "summon" and again["text"] == "why" and not d.running
    server.cancel()


@pytest.mark.asyncio
async def test_why_pressed_after_its_task_ended_is_not_sent_to_the_ai(home, monkeypatch):
    """The card was made while a task ran. By the press it has ended, and "why" would be an ask."""
    _d, server, r, w = await _agentd(monkeypatch)
    await _say(w, type="prompt", text="!sleep 30")
    await _until(r, lambda m: m.get("kind") == "turn_start")
    await _say(w, type="commands")
    card = (await _until(r, lambda m: m["type"] == "card"))["card"]
    row = next(row for row in card["rows"] if row["title"] == "why")
    assert row["opens"]
    await _say(w, type="stop")
    await _until(r, lambda m: m.get("kind") == "turn_end")
    await _say(w, type="card_action", card="commands", row=row["id"], action="open")
    again = await _until(r, lambda m: m["type"] in ("summon", "card"))
    assert again["type"] == "card"
    assert [row["opens"] for row in again["card"]["rows"] if row["title"] == "why"] == [None]
    server.cancel()
