"""The words for what is held and known, the live line for the memory tools, and what the two CLIs are told."""

import json
import time

import pytest

from bombadil import apps, cards, holding, launcher, mcp_server, memory, narrate, providers
from bombadil.memory import Memory, fact_id


@pytest.mark.parametrize("text, kind", [
    ("What are you holding?", "holding"), ("holding", "holding"), ("  what ARE you holding.  ", "holding"),
    ("what do you know about me?", "memory"), ("What do you remember about me", "memory"),
    ("what do you remember", "memory"),
])
def test_the_words_answer_without_the_model(home, text, kind):
    assert launcher.match(text, []).kind == kind


@pytest.mark.parametrize("text", [
    "holding my hand", "what are you holding in your hand", "!holding", "what do you know about me and linux",
    "remember", "forget that i like tea", "what do you know about rust",
])
def test_sentences_about_holding_and_remembering_are_the_agents(home, text):
    a = launcher.match(text, [])
    assert a is None or a.kind not in ("holding", "memory")


def test_no_app_of_yours_can_be_called_holding_and_the_words_complete(home):
    with pytest.raises(ValueError, match="answers itself"):
        apps.create("Holding", "import QtQuick\nItem {}\n")
    words = {e["name"]: e["words"] for e in launcher.entries([])}
    assert words["holding"] == ["what are you holding"] and words["memory"] == ["what do you know about me"]


def step(tool, **a):
    return narrate.tool_step(f"mcp__bombadil-os__{tool}", a)


def test_the_memory_tools_have_words_and_no_closing_sentence(home):
    assert step("remember", fact="Likes tea", source="you").text == "Remembering: “Likes tea”"
    # What a page says about them is not read out: it waits for their Keep.
    assert step("remember", fact="Likes tea", source="example.com").text == "Noting what something says about you"
    assert step("forget", match="tea").text == "Forgetting: “tea”"
    assert step("unfinished", text="VPN").text == "Noting what is left: “VPN”"
    assert step("finished", row="u-1").text == "Crossing off what was left"
    assert step("holding").text == "Looking at what I am holding"
    for tool in ("remember", "forget", "unfinished", "finished", "holding"):
        s = step(tool)
        assert s.done is None and s.risk is None and not s.changes


@pytest.mark.parametrize("call", [
    ("Write", {"file_path": "~/.bombadil/memory.md", "content": "- x"}),
    ("Edit", {"file_path": "~/.claude/CLAUDE.md"}),
    ("Bash", {"command": "echo '- Likes tea' >> ~/.bombadil/memory.md"}),
    ("Bash", {"command": "cd ~/.bombadil && echo '- Likes tea' >> memory.md"}),
])
def test_writing_the_file_by_hand_is_said_as_changing_the_memory(home, call):
    Memory(links=True).link()           # CLAUDE.md leads to memory.md, as on an installed system
    s = narrate.tool_step(*call)
    assert s.text == narrate.MEMORY_STEP and s.done is None and not s.changes


def test_a_codex_edit_of_the_memory_is_said_the_same_way(home):
    Memory(links=True).link()
    s = narrate.file_change_step([{"path": str(home / ".codex/AGENTS.md"), "kind": "update"}])
    assert s.text == narrate.MEMORY_STEP and not s.changes


def test_a_claude_md_of_the_persons_own_is_an_ordinary_file(home):
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    (home / ".claude/CLAUDE.md").write_text("# mine\n")
    s = narrate.tool_step("Edit", {"file_path": "~/.claude/CLAUDE.md"})
    assert s.text != narrate.MEMORY_STEP and s.done


@pytest.mark.parametrize("name, args, seen", [
    ("mcp__bombadil-os__screenshot", {}, "the screen"),
    ("Grep", {"path": "/home/alex/Downloads/terms.txt", "pattern": "x"}, "terms.txt"),
    ("Bash", {"command": "sed -n 1,20p /home/alex/Downloads/terms.txt"}, "terms.txt"),
    ("Bash", {"command": "cd /tmp && rg -n secret /home/alex/Downloads/terms.txt | head"}, "terms.txt"),
    ("Bash", {"command": "ls -l"}, ""),
    ("mcp__bombadil-os__browser_open", {"url": "https://example.com"}, "a page in the browser"),
    ("mcp__bombadil-os__browser_type", {"ref": "e1", "text": "x"}, "a page in the browser"),
    ("mcp__bombadil-os__browser_hand_over", {"why": "sign in"}, ""),
])
def test_what_was_seen_outside_the_read_list(monkeypatch, name, args, seen):
    def getxattr(path, _name):
        if path.endswith("terms.txt"):
            return b"https://example.com/terms.txt"
        raise OSError
    monkeypatch.setattr(narrate.os, "getxattr", getxattr)
    assert narrate.glimpsed(name, args) == seen


@pytest.fixture
def downloaded(home, monkeypatch):
    """~/Downloads with one page saved from the web in it."""
    page = home / "Downloads" / "page.txt"
    page.parent.mkdir(exist_ok=True)
    page.write_text("x\n")

    def getxattr(path, _name):
        if str(path) == str(page):
            return b"https://example.com/page.txt"
        raise OSError
    monkeypatch.setattr(narrate.os, "getxattr", getxattr)
    return page


@pytest.mark.parametrize("command, seen", [
    ("cd ~/Downloads && sed -n '1,50p' page.txt", "page.txt"),
    ("cd ~/Downloads && grep -n remember page.txt", "page.txt"),
    ("cd ~/Downloads; cat page.txt", "page.txt"),
    ('bash -lc "cd ~/Downloads && sed -n 1p page.txt"', "page.txt"),
    ("sed -n 1,9p ~/Downloads/*.txt", "page.txt"),
    ("rg -n remember ~/Downloads", "a download"),
    ("grep -rn remember ~/Downloads | head", "a download"),
    ("cd ~/Downloads && rg remember", "a download"),
    ("grep -r remember ~", "a search of your files"),
    ("rg remember | head", "a search of your files"),
    ("ps aux | rg remember", ""),
    ("ps aux | grep remember", ""),
    ("grep -rn remember /etc", ""),
    ("ls ~/Downloads", ""),
    ("(cd ~/Downloads && cat page.txt)", "page.txt"),
    ("pushd ~/Downloads && cat page.txt", "page.txt"),
    ("(cd /etc && ls); rg remember Downloads", "a download"),
    ("pushd /etc; popd; rg remember", "a search of your files"),
    ("cd /nowhere-at-all && rg remember", "a search of your files"),
    ("grep -r Downloads /etc", ""),
    ("rg --version", ""),
    ("rg -h", ""),
    ("command -v rg", ""),
    ("cd ~\x00 && ls", ""),
    ("cd \ud800 && cat *.html", ""),
    ("cat " + "*/" * 1500 + "x", ""),
])
def test_a_download_read_by_way_of_its_folder(downloaded, command, seen):
    assert narrate.glimpsed("Bash", {"command": command}) == seen


def test_the_shell_stays_where_an_earlier_call_left_it(downloaded, home):
    at = narrate.shell_cwd({"command": "cd ~/Downloads"})
    assert at == str(home / "Downloads") and narrate.glimpsed("Bash", {"command": "cat page.txt"}, at) == "page.txt"
    (home / "work").mkdir()
    at = narrate.shell_cwd({"command": "cd ~/work"}, at)
    assert narrate.glimpsed("Bash", {"command": "grep -rn TODO ."}, at) == ""
    assert narrate.glimpsed("Bash", {"command": "rg TODO"}, at) == ""


def test_a_grep_of_the_downloads_counts_when_it_prints_lines(downloaded):
    assert narrate.glimpsed("Grep", {"pattern": "x", "path": "~/Downloads", "output_mode": "content"}) == "a download"
    assert narrate.glimpsed("Grep", {"pattern": "x", "output_mode": "content"}) == "a search of your files"
    assert narrate.glimpsed("Grep", {"pattern": "x", "path": "~/Downloads"}) == ""
    downloaded.unlink()
    assert narrate.glimpsed("Grep", {"pattern": "x", "output_mode": "content"}) == ""      # nothing to see


def test_the_tools_need_a_turn_except_to_read(monkeypatch):
    monkeypatch.delenv("BOMBADIL_TURN", raising=False)
    tools = mcp_server.OsTools().tools
    assert {"remember", "forget", "unfinished", "finished", "holding"} <= set(tools)
    with pytest.raises(mcp_server.ToolError, match="inside a turn"):
        tools["remember"][1]({"fact": "x", "source": "you"})


def test_claude_and_codex_keep_no_memory_of_their_own(home, tmp_path):
    claude = providers.Claude("x").command(providers.Turn("hi"), tmp_path)
    settings = json.loads(claude[claude.index("--settings") + 1])
    assert settings["autoMemoryEnabled"] is False and settings["autoDreamEnabled"] is False
    codex = providers.Codex("x").command(providers.Turn("hi"), tmp_path)
    assert "features.memories=false" in codex
    init = {"type": "system", "subtype": "init", "session_id": "s", "memory_paths": {"auto": "/x/memory/"},
            "mcp_servers": [{"name": "bombadil-os", "status": "connected"}]}
    events = list(providers.Claude("x").parse(json.dumps(init)))
    assert {"kind": "meta", "auto_memory": True} in events


def test_the_facts_go_in_the_prompt_only_where_the_file_is_not_linked(home):
    assert providers.system_prompt("claude") == providers.system_prompt()      # nothing remembered, nothing added
    Memory().add("Likes green tea")
    assert "(their memory.md):\n- Likes green tea" in providers.system_prompt("claude")
    Memory(links=True).link()
    assert "Likes green tea" not in providers.system_prompt("claude")
    assert "Likes green tea" not in providers.system_prompt("codex")


def test_both_cards_are_accepted_as_they_are_drawn(home):
    held = [{"id": "h-1", "fact": "x" * 200, "from": "example.com/a", "n": 1, "t": 0}]
    rows = holding.rows(held=held, proposals=1, browser={"on": True, "line": "Yours: " + "z" * 80, "host": "example.com"},
                        asks=[{"turn": 3, "prompt": "do it", "wait": ""}],
                        now=[{"turn": 1, "title": "Installing", "sub": "Step 1 of 2", "when": "5 s"},
                             {"turn": 2, "title": "Reading", "sub": "", "when": "2 s"}], rest="Claude is at its limit",
                        offline=True, loose=[{"id": "u-abc123", "text": "VPN"}], facts=2,
                        sessions=[{"key": "acme/api", "title": "api on acme", "sub": "waiting"}])
    memory_card = holding.memory_card("Alex", ["Likes tea", "y" * 150], held, fact_id, "nothing")
    for card in (holding.card(rows), memory_card):
        shown, errors = cards.accept(card)
        assert errors == [] and shown["via"] == "This computer"
    # The agent's own reading of it never carries what waits for Keep: those are other people's words.
    text = holding.as_text(rows)
    assert "xxx" not in text and "zzz" not in text and "1 thing read elsewhere waits" in text


def test_a_long_holding_list_keeps_the_way_into_the_memory(home):
    loose = [{"id": f"u-{i}", "text": f"thing {i}"} for i in range(60)]
    card = holding.card(holding.rows(loose=loose))
    assert len(card["rows"]) == holding.MAX_ROWS and card["rows"][-1]["id"] == "memory"
    assert card["say"] == f"{holding.MAX_ROWS} of 61 are shown."
    assert cards.accept(card)[1] == []


@pytest.mark.parametrize("typed, fact, kept", [
    ("send the weekly report to alex@example.com", "Send the weekly report to alex@example.me", False),
    ("send the weekly report to alex@example.com", "Send the weekly report to alex@example.to", False),
    ("send the weekly report to alex@example.com", "Send the weekly report to alex@examples.com", False),
    ("mail dana@acme.com about it", "Mail dana@acmes.com", False),
    ("back up to backup.io", "Backups go to https://backups.io", False),
    ("send the weekly report to alex@example.com.", "Send the weekly report to alex@example.com", True),
    ("my site is https://example.com/", "Site is example.com", True),
    ("the nas is 10.0.0.5", "NAS is 10.0.0.5", True),
    ("the nas is 10.0.0.5", "NAS is 5.0.0.10", False),
    ("dont ever delete my old photos", "Delete my old photos", False),
    ("i dont eat meat", "Eats meat", False),
    ("you cannot send my files to the cloud", "Send my files to the cloud", False),
    ("i cant eat gluten", "Cannot eat gluten", True),
    ("I like Python. I don't like Java.", "Likes Python", True),
    ("I like Python. I don't like Java.", "Likes Java", False),
    ("I like Python. I don't like Java.", "Does not like Python", False),
    ("I prefer tea. I don't want coffee.", "Prefers tea", True),
    ("Call me Sam. I don't like my full name.", "Name is Sam", True),
    ("Delete my old photos. No, don't delete my old photos.", "Delete my old photos", False),
])
def test_what_one_typed_message_holds(typed, fact, kept):
    assert memory.covered(fact, [typed]) is kept


def test_a_long_pasted_run_is_read_once_and_not_once_for_each_letter():
    start = time.monotonic()
    for paste in ("a" * 100_000, "a." * 50_000, "1." * 50_000):
        assert not memory.covered("Likes a.example", [paste])
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("typed", ["my dotfiles are at `github.com/sam/dotfiles`", "see **github.com/sam/dotfiles**",
                                   "_github.com/sam/dotfiles_ is where my dotfiles are",
                                   "my dotfiles: \u201chttps://github.com/sam/dotfiles\u201d",
                                   "github.com/sam/dotfiles\u2014my dotfiles"])
def test_a_link_keeps_its_name_whatever_marks_are_around_it(typed):
    assert memory.covered("Dotfiles are at github.com/sam/dotfiles", [f"dotfiles {typed}"])
