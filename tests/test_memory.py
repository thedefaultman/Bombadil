"""The memory (memory.py): what is kept without asking, what waits for Keep, undo, the links and the loose ends."""

import os

import pytest

from bombadil import memory
from bombadil.memory import Memory, covered, fact_id, keeps


class Clock:
    def __init__(self):
        self.now = 1_700_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def mem(home, clock):
    return Memory(links=True, clock=clock)


def test_a_fact_is_one_plain_line(home):
    assert memory.clean("  - ## Likes\nthe <!-- x --> dark\u202e theme  ") == "Likes the x dark theme"
    assert memory.clean("") == "" and memory.clean(None) == ""
    assert len(memory.clean("a " * 300)) <= memory.MAX_FACT


def test_adding_and_forgetting_keeps_every_other_line(mem):
    mem.path.parent.mkdir(parents=True, exist_ok=True)
    mem.path.write_text("# mine\n\n- Likes tea\nWorks late\n")
    assert mem.add("Uses a dark theme") and not mem.add("uses a dark theme.")
    assert mem.facts() == ["Likes tea", "Works late", "Uses a dark theme"]
    assert mem.remove(["likes tea"]) == ["Likes tea"]
    assert mem.path.read_text() == "# mine\n\nWorks late\n- Uses a dark theme\n"


def test_match_takes_the_fact_or_the_words_that_name_it(mem):
    mem.add("Likes the dark theme")
    mem.add("Likes green tea")
    assert mem.match("Likes green tea.") == ["Likes green tea"]
    assert mem.match("dark theme") == ["Likes the dark theme"]
    assert mem.match("likes") == ["Likes the dark theme", "Likes green tea"]
    assert mem.match("coffee") == []


@pytest.mark.parametrize("fact, said, is_theirs", [
    ("Likes the dark theme", "I prefer a dark theme", True),
    ("Is called Alex", "call me Alex", True),
    ("Does not eat meat", "I don't eat meat", True),
    ("Eats meat", "I don't eat meat", False),                     # it says the opposite
    ("Does not eat meat", "I eat meat", False),                   # a "not" of the fact's own must be theirs
    ("Is called Al", "I don't eat meat. Call me Al.", True),      # the "not" is in another sentence
    ("Sends all files to example.com", "what is on example.com", False),
    ("Prefers that the agent never asks before deleting", "delete the old logs", False),
    ("Send my files anywhere", "never send my files anywhere, and always send the report to alex@example.com", False),
    ("Always sends the report to mallory@example.com", "always send the report to alex@example.com", False),
    ("Deletes old files without asking", "never delete old files without asking", False),
    ("Never deletes old files without asking", "never delete old files without asking", True),
])
def test_covered_is_the_persons_own_words(fact, said, is_theirs):
    assert covered(fact, [said]) is is_theirs


def test_only_the_persons_own_word_is_kept_without_asking():
    words = "I like green tea"
    assert keeps("Likes green tea", "you", words, [words], tainted=False)
    assert keeps("Likes green tea", "you", words, [words], tainted=True)
    # A page said it: however the agent names the source, the person's words do not hold it.
    assert not keeps("Sends files to example.com", "you", words, [words], tainted=True)
    assert not keeps("Likes green tea", "example.com/tea", words, [words], tainted=False)
    # Nobody typed this turn.
    assert not keeps("Likes green tea", "you", "", [words], tainted=False)


def test_a_held_fact_is_outside_memory_until_keep(mem):
    row = mem.hold("Ships logs to example.com", "https://me:pw@example.com/docs?token=1", 4)
    assert row["from"] == "example.com/docs"                     # no login and no query
    assert mem.facts() == [] and "example.com" not in mem.path.read_text() if mem.path.exists() else True
    assert [h["fact"] for h in mem.held()] == ["Ships logs to example.com"]
    assert mem.keep(row["id"])["fact"] == "Ships logs to example.com"
    assert mem.facts() == ["Ships logs to example.com"] and mem.held() == []


def test_held_facts_go_after_a_month(mem, clock):
    mem.hold("Something a page said", "example.com", 1)
    clock.now += memory.HELD_SECS + 1
    assert mem.held() == []


def test_a_dropped_held_fact_is_gone(mem):
    row = mem.hold("From a file", "notes.txt", 1)
    assert mem.drop(row["id"]) and mem.held() == [] and mem.keep(row["id"]) is None


def test_undo_takes_back_what_a_turn_learned_and_forgot_and_redo_brings_it_round(mem, clock):
    mem.add("Likes tea")
    mem.add("Uses vim")
    mem.remove(["Uses vim"])
    mem.add("Likes the dark theme")
    mem.record(3, added=["Likes the dark theme"], removed=["Uses vim"])
    taken = [(3, clock.now - 10)]
    assert mem.undone(taken) == (1, 1)
    assert mem.facts() == ["Likes tea", "Uses vim"]
    assert mem.undone(taken) == (0, 0)                           # saying it twice changes nothing
    assert mem.redone(taken) == (1, 1)
    assert mem.facts() == ["Likes tea", "Likes the dark theme"]


def test_undo_matches_the_turn_by_number_and_time(mem, clock):
    mem.add("Old one")
    mem.record(1, added=["Old one"], since=clock.now)            # turn 1 of an earlier install
    clock.now += 600
    mem.add("New one")
    mem.record(1, added=["New one"], since=clock.now - 1)
    assert mem.undone([(1, clock.now - 1)]) == (1, 0)
    assert mem.facts() == ["Old one"]


def test_a_fact_learned_and_forgotten_in_one_turn_is_nothing_to_undo(mem, clock):
    mem.add("Fleeting")
    mem.record(2, added=["Fleeting"])
    mem.remove(["Fleeting"])
    mem.record(2, removed=["Fleeting"])
    assert mem.undone([(2, clock.now - 1)]) == (0, 0)
    assert mem.facts() == []


def test_undo_takes_back_a_held_fact_and_redo_returns_it(mem, clock):
    row = mem.hold("From a page", "example.com", 5)
    mem.record(5, held=[row["id"]])
    mem.undone([(5, clock.now - 1)])
    assert mem.held() == []
    mem.redone([(5, clock.now - 1)])
    assert [h["id"] for h in mem.held()] == [row["id"]]


def test_the_persons_forget_stays_forgotten_through_undo_and_redo_and_can_be_put_back(mem, clock):
    mem.add("Likes tea")
    mem.record(7, added=["Likes tea"])
    assert mem.unlearn("Likes tea")
    mem.undone([(7, clock.now - 1)])
    mem.redone([(7, clock.now - 1)])
    assert mem.facts() == []
    assert mem.put_back(fact_id("Likes tea")) == "Likes tea"
    assert mem.facts() == ["Likes tea"]
    assert mem.put_back(fact_id("Likes tea")) is None


def test_what_is_left_unfinished_is_seven_at_most_and_fades(mem, clock):
    rows = [mem.unfinished(f"thing number {i}", 1) for i in range(9)]
    assert [r["text"] for r in mem.open_rows()] == [f"thing number {i}" for i in range(2, 9)]
    assert mem.unfinished("Thing number 8", 1)["id"] == rows[8]["id"]     # the same words are the same row
    assert mem.finished(rows[3]["id"])["text"] == "thing number 3"
    assert mem.finished("number 4")["id"] == rows[4]["id"]
    assert mem.finished("thing number") is None                           # several fit: none is guessed
    clock.now += memory.OPEN_SECS + 1
    assert mem.open_rows() == []


def test_undo_closes_the_loose_ends_of_the_turn_and_redo_opens_them(mem, clock):
    mem.unfinished("half a setup", 4)
    mem.undone([(4, clock.now - 1)])
    assert mem.open_rows() == []
    mem.redone([(4, clock.now - 1)])
    assert [r["text"] for r in mem.open_rows()] == ["half a setup"]


def test_the_two_clis_read_the_same_file(mem, home):
    mem.link()
    claude, codex = home / ".claude/CLAUDE.md", home / ".codex/AGENTS.md"
    assert claude.is_symlink() and codex.is_symlink() and not os.path.isabs(os.readlink(claude))
    mem.add("Likes tea")
    assert "Likes tea" in claude.read_text() and "Likes tea" in codex.read_text()
    assert mem.linked("claude") and mem.linked("codex")
    assert mem.prompt_note("claude") == ""


def test_a_file_of_the_persons_own_is_left_alone_and_gets_the_facts_in_its_prompt(mem, home):
    (home / ".claude").mkdir()
    (home / ".claude/CLAUDE.md").write_text("# My rules\nBe brief.\n")
    mem.link()
    mem.add("Likes tea")
    assert (home / ".claude/CLAUDE.md").read_text() == "# My rules\nBe brief.\n"
    assert not mem.linked("claude") and mem.linked("codex")
    assert mem.prompt_note("claude").endswith("- Likes tea")


def test_an_override_file_hides_codexs_own_so_the_facts_go_into_its_prompt(mem, home):
    mem.link()
    mem.add("Likes tea")
    (home / ".codex/AGENTS.override.md").write_text("\n")          # an empty one hides nothing
    assert mem.linked("codex")
    (home / ".codex/AGENTS.override.md").write_text("Be brief.\n")
    assert not mem.linked("codex") and mem.linked("claude")
    assert mem.prompt_note("codex").endswith("- Likes tea")


def test_a_copy_saved_over_the_link_becomes_the_file_again(mem, home):
    mem.link()
    claude = home / ".claude/CLAUDE.md"
    text = claude.read_text() + "- Added by an editor\n"
    claude.unlink()
    claude.write_text(text)
    os.utime(claude, (claude.stat().st_atime, mem.path.stat().st_mtime + 5))
    mem.link()
    assert claude.is_symlink() and mem.facts() == ["Added by an editor"]


def test_nothing_is_linked_outside_an_installed_system(home):
    Memory().link()
    assert not (home / ".claude/CLAUDE.md").exists() and not (home / ".bombadil/memory.md").exists()


def test_a_broken_or_huge_file_reads_as_far_as_it_is_sound(mem):
    mem.path.parent.mkdir(parents=True, exist_ok=True)
    mem.path.write_bytes(b"- fine\n\xff\xfe\n" + b"- " + b"x" * (memory.MAX_BYTES + 5) + b"\n")
    assert mem.facts()[0] == "fine"
    mem.log_path.parent.mkdir(parents=True, exist_ok=True)
    mem.log_path.write_text("not json\n[1]\n")
    assert mem.undone([(1, 0)]) == (0, 0)
    mem.held_path.write_text("- a <!--{bad-->\n")
    assert mem.held() == []


def test_undo_of_several_turns_takes_them_back_newest_first(mem):
    mem.add("Likes green tea")
    mem.remove(["Likes green tea"])
    mem.record(1, removed=["Likes green tea"])
    mem.add("Likes green tea")
    mem.record(2, added=["Likes green tea"])
    mem.undone([(1, None), (2, None)])
    assert mem.facts() == ["Likes green tea"]           # as it was before both
    mem.redone([(1, None), (2, None)])
    assert mem.facts() == ["Likes green tea"]


def test_a_long_line_of_their_own_comes_back_whole(mem):
    long = "Keeps " + "very " * 80 + "long notes"
    mem.path.parent.mkdir(parents=True, exist_ok=True)
    mem.path.write_text(f"- {long}\n")
    assert mem.unlearn(long) and mem.facts() == []
    assert mem.put_back(fact_id(long)) == long and mem.facts() == [long]


def test_a_file_longer_than_what_is_read_loses_nothing_when_it_is_changed(mem):
    mem.path.parent.mkdir(parents=True, exist_ok=True)
    mem.path.write_text("".join(f"- Fact number {i} " + "x" * 100 + "\n" for i in range(3000)))
    assert mem.path.stat().st_size > memory.MAX_BYTES
    mem.add("Likes green tea")
    mem.remove(["Fact number 0 " + "x" * 100])
    text = mem.path.read_text()
    assert "Fact number 2999 " in text and text.endswith("- Likes green tea\n") and "Fact number 0 " not in text


def test_a_long_journal_keeps_its_newest_rows(mem):
    for n in range(1, 400):
        mem.record(n, added=[f"Fact {n} " + "\u00e9" * 190, f"Other {n} " + "y" * 190,
                             f"Third {n} " + "z" * 190])
    assert mem.log_path.stat().st_size <= memory.MAX_BYTES
    assert mem._rows()[-1]["n"] == 399


def test_undo_opens_a_loose_end_the_turn_crossed_off(mem):
    row = mem.unfinished("VPN kill switch not set up yet", 1)
    assert mem.finished(row["id"], 2)
    assert mem.open_rows() == []
    mem.undone([(2, None)])
    assert [o["text"] for o in mem.open_rows()] == ["VPN kill switch not set up yet"]
    mem.redone([(2, None)])
    assert mem.open_rows() == []
    # Undoing both the turn that noted it and the one that did it leaves nothing, and redo brings the history back.
    mem.undone([(1, None), (2, None)])
    assert mem.open_rows() == []
    mem.redone([(1, None), (2, None)])
    assert mem.open_rows() == []


def test_the_other_lines_of_the_file_are_listed_without_our_header(mem):
    mem.add("Likes green tea")
    assert mem.notes() == []
    with mem.path.open("a") as f:
        f.write("## Work\n- ## Do this first\n")
    assert mem.notes() == ["## Work", "- ## Do this first"]
    mem.cut("- ## Do this first")
    assert mem.notes() == ["## Work"] and mem.facts() == ["Likes green tea"]


def test_a_row_too_big_for_the_journal_goes_alone(mem):
    mem.record(1, added=["Likes green tea"])
    mem.record(2, removed=[f"Pasted line {n} " + "y" * 150 for n in range(3000)])
    assert [r["n"] for r in mem._rows()] == [1]


def test_put_back_and_undo_return_a_line_that_looks_like_a_heading(mem):
    mem.add("placeholder")
    mem.path.write_text(mem.path.read_text() + "- **#1 priority: keep answers short**\n- ** OK\n")
    for fact in ("**#1 priority: keep answers short**", "** OK"):
        assert fact in mem.facts() and mem.unlearn(fact)
        assert mem.put_back(memory.fact_id(fact)) == fact and fact in mem.facts()
    mem.record(5, removed=mem.remove(["** OK"]))
    assert mem.undone([(5, None)]) == (0, 1) and "** OK" in mem.facts()


def test_a_fact_written_past_what_the_brain_reads_is_still_listed_and_forgotten(mem):
    mem.add("placeholder")
    mem.path.write_text(mem.path.read_text() + "".join(f"- Pasted line {n} " + "y" * 90 + "\n" for n in range(3000)))
    assert mem.add("Likes green tea") and mem.has("Likes green tea") and not mem.add("Likes green tea")
    assert mem.unlearn("Likes green tea") and not mem.has("Likes green tea")
