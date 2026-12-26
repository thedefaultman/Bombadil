"""The reading panel's reader of marks (bombadil/blocks.py). An answer can quote web pages and mail, so what matters as
much as what it draws is what it never does: no HTML, no image, no link to press, nothing that draws as nothing."""

import time

import pytest

from bombadil import blocks

ANSWER = """Use a **nightly timer**. It also runs a backup that was missed.

## Set it up
1. Plug in the disk. It mounts at `/run/media/alex/Backup`.
2. Save this as `~/bin/backup-photos.sh`:

```sh
#!/bin/sh
rsync -a --delete ~/Pictures/ /run/media/alex/Backup/Pictures/
```

- see [the manual](https://example.com/rsync)
  and read it
> quoted
> twice

| disk | free |
|------|-----:|
| sda  | 1.8T |
"""


def kinds(found):
    return [b["kind"] for b in found]


def test_an_answer_becomes_blocks_in_order_with_its_marks_taken_off():
    found = blocks.parse(ANSWER)
    assert kinds(found) == ["p", "h", "li", "li", "code", "li", "quote", "table"]
    assert found[0]["runs"] == [{"t": "Use a "}, {"b": True, "t": "nightly timer"},
                                {"t": ". It also runs a backup that was missed."}]
    assert found[1] == {"kind": "h", "level": 2, "runs": [{"t": "Set it up"}]}
    assert [found[2]["mark"], found[3]["mark"], found[5]["mark"]] == ["1.", "2.", "•"]
    assert {"t": "/run/media/alex/Backup", "c": True} in found[2]["runs"]
    assert found[4] == {"kind": "code", "lang": "sh",
                        "text": "#!/bin/sh\nrsync -a --delete ~/Pictures/ /run/media/alex/Backup/Pictures/"}
    assert blocks.words(found[5]) == "see the manual\nand read it"
    assert {"t": "the manual", "u": "https://example.com/rsync"} in found[5]["runs"]
    assert blocks.words(found[6]) == "quoted\ntwice"
    assert found[7]["rows"] == [[[{"t": "disk"}], [{"t": "free"}]], [[{"t": "sda"}], [{"t": "1.8T"}]]]


@pytest.mark.parametrize("text", [
    "Installed ffmpeg.",
    "Run it on *.py and *.txt files, 2 * 3 * 4 times.",
    "It reads __init__.py and some_file_name.txt.",
    "A lone ` backtick and a lone ** pair.",
    "[not a link] and (brackets) <b>not html</b> & an ampersand",
    "Look in src/**/*.ts and docs/**/*.md today.",
    "It skips **/node_modules and **/dist by default.",
    "Delete ~/.cache/**/* with care, then */build/*.o and *.tmp files.",
    "It ignores **/node_modules/** and build/** entirely.",
    "Removed build-*, dist-* and out-* from the project.",
    "Old logs: syslog-*, auth-*, ~/.cache/yay-*, /tmp/paru-*",
])
def test_what_only_looks_like_a_mark_stays_as_written(text):
    assert blocks.parse(text) == [{"kind": "p", "runs": [{"t": text}]}]
    assert not blocks.marked(blocks.parse(text))


def test_an_image_is_words_and_an_address_never_a_picture_and_a_link_is_never_a_button():
    found = blocks.parse('![a chart](http://tracker.example.com/p.png "t") <img src=x onerror=y>')
    assert found == [{"kind": "p", "runs": [{"t": "a chart (http://tracker.example.com/p.png) <img src=x onerror=y>"}]}]
    [p] = blocks.parse("[Sign in](https://evil.example.net/login)")
    assert p["runs"] == [{"t": "Sign in", "u": "https://evil.example.net/login"}]     # the address is always beside it
    [bare] = blocks.parse("<https://example.com> and [https://example.com](https://example.com)")
    assert "u" not in bare["runs"][-1]


def test_nothing_that_draws_as_nothing_or_turns_words_around_gets_through():
    [p] = blocks.parse("pay \u202egpj.exe\u202c now \u200b and \x07\x1b[31m red")
    assert blocks.words(p) == "pay gpj.exe now  and [31m red"
    assert blocks.clean("a\r\nb\rc") == "a\nb\nc"


def test_fences_keep_what_is_inside_and_an_unclosed_one_keeps_the_rest():
    assert blocks.parse("```\n# not a heading\n- not a list\n```") == [
        {"kind": "code", "lang": "", "text": "# not a heading\n- not a list"}]
    assert blocks.parse("````\n```\nstill code\n````") == [{"kind": "code", "lang": "", "text": "```\nstill code"}]
    assert blocks.parse("~~~py\nx = 1") == [{"kind": "code", "lang": "py", "text": "x = 1"}]
    [_, code] = blocks.parse("1. do:\n   ```\n   ls -la\n   ```")
    assert code["text"] == "ls -la"                                                  # the list's indent is not in it


@pytest.mark.parametrize("text, bold", [
    ("I edited **/etc/pacman.conf** to enable multilib.", ["/etc/pacman.conf"]),
    ("Your **/home** partition is 92% full.", ["/home"]),
    ("**Downloads/**: 4 GB", ["Downloads/"]),
    ("It needs **read**/**write** access.", ["read", "write"]),
    ("Choose **On**/**Off**.", ["On", "Off"]),
])
def test_a_bold_path_or_folder_is_bold(text, bold):
    [p] = blocks.parse(text)
    assert [r["t"] for r in p["runs"] if r.get("b")] == bold, p
    assert "*" not in blocks.words(p)


def test_code_keeps_its_tabs():
    [code] = blocks.parse("```make\nall:\n\trsync -a from to\n```")
    assert code["text"] == "all:\n\trsync -a from to"
    [_, code] = blocks.parse("- write:\n  ```\n  a:\n  \tb\n  ```")
    assert code["text"] == "a:\n\tb"


def test_a_table_never_loses_a_word():
    [t] = blocks.parse("| a | b |\n|---|---|\n| 1 | `x|y` |\n| p \\| q | r |")
    assert t["rows"][1][1] == [{"t": "x|y", "c": True}] and t["rows"][2][0] == [{"t": "p | q"}]
    # A row with more cells than the head, or a table too wide to draw, is shown as it was written.
    for raw in ("| a |\n|---|\n| 1 | 2 |", "|a|b|c|d|e|f|g|\n|-|-|-|-|-|-|-|\n|1|2|3|4|5|6|7|"):
        assert blocks.parse(raw) == [{"kind": "code", "lang": "", "text": raw}]


def test_the_line_is_given_the_first_thing_said_and_knows_when_there_is_more():
    found = blocks.parse(ANSWER)
    assert blocks.preview(found) == "Use a nightly timer. It also runs a backup that was missed."
    assert blocks.marked(found) and blocks.long(found)
    assert blocks.preview(blocks.parse("# Title\n\nWords.")) == "Title Words."
    assert blocks.preview(blocks.parse("- one\n- two")) == "• one"
    assert blocks.preview(blocks.parse("x" * 900)).endswith("…")
    assert not blocks.long(blocks.parse("Done.")) and not blocks.marked(blocks.parse("Done."))
    short = blocks.parse("Done.\n\nIt is on.")               # two lines' worth: said whole, nothing more to read
    assert blocks.preview(short) == "Done. It is on." and not blocks.long(short) and not blocks.marked(short)
    assert blocks.long(blocks.parse("word " * 80))           # more than the line's four lines
    assert blocks.long(blocks.parse("a\nb\nc\nd\ne"))
    assert blocks.long(blocks.parse("```\nls\n```"))
    assert not blocks.parse("") and not blocks.long([]) and not blocks.marked([])


def test_a_very_long_answer_is_cut_and_says_so():
    found = blocks.parse("para\n\n" * 2000)
    assert len(found) <= blocks.MAX_BLOCKS + 1 and blocks.words(found[-1]) == blocks.CUT


@pytest.mark.parametrize("hostile", [
    "*" * 30_000 + " a" * 15_000,
    "**a " * 15_000,
    "[a](" * 15_000,
    "`a " * 20_000,
    "[" * 60_000,
    "> " * 30_000,
    "|" * 30_000 + "\n" + "|-" * 15_000,
])
def test_hostile_text_is_read_quickly(hostile):
    started = time.monotonic()
    blocks.parse(hostile)
    assert time.monotonic() - started < 2.0
