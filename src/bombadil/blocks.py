"""The few marks Bombadil's reader draws, read into plain data.

An answer can quote web pages and mail, so it is never handed to a markdown or HTML engine. This reads a small set of
marks (headings, paragraphs, lists, fenced code, quotes, tables, and bold, italic, code and links inside a line) into
blocks of runs, and the shell draws each run as plain text. Anything else stays the characters it is. An image is never
loaded: it reads as its words and its address. A link is never a button: its address is written beside its words.

Underscores are not marks here, unlike in markdown: an answer about code says `__init__.py` far more often than it says
_this_, and eating an underscore would change a name the person may copy.

A block is {"kind": "p"|"h"|"li"|"quote"|"code"|"table"|"rule", ...}. A run is {"t": text} with "b", "i", "c" (code)
and "u" (a link's address) when they apply.
"""

import re

from . import plaintext

MAX_CHARS = 60_000      # what the reader draws of one answer; Copy still has all of it
MAX_BLOCKS = 500
MAX_COLUMNS = 6         # a wider table is shown as the text it was written as
MAX_DEPTH = 3
SPAN = 4_000            # how far a closing mark is looked for
TRIES = 24              # and how many that do not fit are passed over, so a page of stars costs a page of work
CUT = "The rest is too long to draw here. Copy takes all of it."

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_FENCE = re.compile(r"^([ \t]{0,8})(`{3,}|~{3,})[ \t]*([^`\s]{0,30})[^`]*$")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_ITEM = re.compile(r"^([ \t]*)([-*+•]|\d{1,9}[.)])[ \t]+(.*)$")
_QUOTE = re.compile(r"^ {0,3}>[ \t]?(.*)$")
_SEPARATOR = re.compile(r"^[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_LINK = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\]){0,500})\]\("
                   r"[ \t]*<?((?:[^\s()<>]|\([^\s()<>]*\)){1,2000})>?(?:[ \t]+\"[^\"\n]{0,200}\")?[ \t]*\)")
_ESCAPABLE = set("\\`*_{}[]()<>#+-.!|~\"'")


def clean(text) -> str:
    """The text with nothing in it that draws as nothing or moves the words around."""
    s = str(text if text is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", plaintext.strip(s))


def _dedent(line: str, width: int) -> str:
    """The line without up to `width` columns of leading space. A tab past them stays a tab."""
    i = column = 0
    while i < len(line) and column < width and line[i] in " \t":
        column += 4 - column % 4 if line[i] == "\t" else 1
        i += 1
    return line[i:]


def parse(text, limit: int | None = MAX_CHARS) -> list[dict]:
    """An answer as blocks, in order. Never raises on odd input. `limit` is how much of it the panel draws; Copy of a
    code block passes None, so that the whole block goes."""
    s = clean(text)
    cut = limit is not None and len(s) > limit
    raw = (s[:limit] if cut else s).split("\n")     # a code block keeps its tabs: a Makefile copied must still work
    lines = [line.expandtabs(4) for line in raw]
    out: list[dict] = []
    para: list[str] = []
    quote: list[str] = []

    def flush():
        if para:
            out.append({"kind": "p", "runs": runs("\n".join(para))})
            para.clear()
        if quote:
            out.append({"kind": "quote", "runs": runs("\n".join(quote).strip("\n"))})
            quote.clear()

    i, n = 0, len(lines)
    while i < n and len(out) < MAX_BLOCKS:
        line = lines[i]
        if m := _FENCE.match(line):
            flush()
            indent, fence, lang = len(m[1]), m[2], m[3]
            body = []
            i += 1
            while i < n:
                end = lines[i].strip()
                if end.startswith(fence) and end == end[0] * len(end):
                    i += 1
                    break
                body.append(_dedent(raw[i], indent))
                i += 1
            out.append({"kind": "code", "lang": lang, "text": "\n".join(body)})
            continue
        if not line.strip():
            flush()
            i += 1
            continue
        if q := _QUOTE.match(line):
            if para:
                flush()
            quote.append(q[1])
            i += 1
            continue
        if quote:
            flush()
        if m := _HEADING.match(line):
            flush()
            out.append({"kind": "h", "level": min(len(m[1]), 3), "runs": runs(m[2])})
            i += 1
            continue
        if _RULE.match(line):
            flush()
            out.append({"kind": "rule"})
            i += 1
            continue
        if "|" in line and i + 1 < n and "|" in lines[i + 1] and _SEPARATOR.match(lines[i + 1]):
            flush()
            i = _table(lines, i, out, raw)
            continue
        if m := _ITEM.match(line):
            flush()
            i = _item(lines, i, m, out)
            continue
        if not para and line.startswith("    ") and (not out or out[-1]["kind"] != "li"):
            flush()
            body = []
            while i < n and (lines[i].startswith("    ") or not lines[i].strip()):
                body.append(_dedent(raw[i], 4))
                i += 1
            out.append({"kind": "code", "lang": "", "text": "\n".join(body).rstrip()})
            continue
        para.append(line.strip())
        i += 1
    flush()
    if cut or i < n:
        out.append({"kind": "p", "runs": [{"t": CUT, "i": True}]})
    return out


def _item(lines: list[str], i: int, m: re.Match, out: list[dict]) -> int:
    """A list item and the lines that carry on from it; returns where the next block starts."""
    indent, mark, words = len(m[1]), m[2], [m[3]]
    i += 1
    while i < len(lines):
        line = lines[i]
        if not line.strip() or _ITEM.match(line) or _FENCE.match(line) or _HEADING.match(line):
            break
        if len(line) - len(line.lstrip(" ")) <= indent:
            break
        words.append(line.strip())
        i += 1
    bullet = "•" if mark in "-*+•" else mark[:-1] + "."
    out.append({"kind": "li", "depth": min(indent // 2, MAX_DEPTH), "mark": bullet, "runs": runs("\n".join(words))})
    return i


def _cells(line: str) -> list[str]:
    line = line.strip()
    line = line.removeprefix("|")
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells, cell, code, i = [], [], False, 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and line.startswith("|", i + 1):     # an escaped bar is a bar
            cell.append("|")
            i += 2
            continue
        if ch == "`":
            code = not code
        if ch == "|" and not code:                           # a bar in code stays in it: nothing may be lost
            cells.append("".join(cell).strip())
            cell = []
        else:
            cell.append(ch)
        i += 1
    cells.append("".join(cell).strip())
    return cells


def _table(lines: list[str], i: int, out: list[dict], raw: list[str]) -> int:
    """A table from its header line; one too wide to draw is left as written."""
    start = i
    head = _cells(lines[i])
    i += 2
    rows = [head]
    while i < len(lines) and "|" in lines[i] and lines[i].strip():
        rows.append(_cells(lines[i]))
        i += 1
    if len(head) > MAX_COLUMNS:
        out.append({"kind": "code", "lang": "", "text": "\n".join(raw[start:i])})
        return i
    width = len(head)
    if any(len(r) > width for r in rows):       # cells the header has no column for: keep every word as written
        out.append({"kind": "code", "lang": "", "text": "\n".join(raw[start:i])})
        return i
    out.append({"kind": "table", "rows": [[runs(c) for c in (r + [""] * width)[:width]] for r in rows]})
    return i


def runs(text: str) -> list[dict]:
    """The words of one block as runs, with the marks taken off and what they mean kept beside each."""
    out: list[dict] = []
    _inline(text, {}, out, 0)
    merged: list[dict] = []
    for run in out:
        if merged and {k: v for k, v in merged[-1].items() if k != "t"} == {k: v for k, v in run.items() if k != "t"}:
            merged[-1]["t"] += run["t"]
        elif run["t"]:
            merged.append(dict(run))
    return merged


def _inline(s: str, flags: dict, out: list[dict], depth: int):
    buf: list[str] = []

    def flush():
        if buf:
            out.append({**flags, "t": "".join(buf)})
            buf.clear()

    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] in _ESCAPABLE:
            buf.append(s[i + 1])
            i += 2
            continue
        if ch == "`":
            ticks = len(s) - i - len(s[i:].lstrip("`"))
            end = _closing_ticks(s, i + ticks, ticks)
            if end < 0:
                buf.append("`" * ticks)
            else:
                flush()
                code = s[i + ticks:end].replace("\n", " ")
                if len(code) > 2 and code[0] == " " == code[-1] and code.strip():
                    code = code[1:-1]
                out.append({**flags, "t": code, "c": True})
                ticks_end = end + ticks
                i = ticks_end
                continue
            i += ticks
            continue
        if ch == "!" and s.startswith("[", i + 1) and (m := _LINK.match(s, i + 1)):
            buf.append(f"{m[1] or 'image'} ({m[2]})")      # an image is never fetched
            i = m.end()
            continue
        if ch == "[" and (m := _LINK.match(s, i)):
            flush()
            label, address = m[1].strip(), m[2]
            out.append({**flags, "t": label or address, **({"u": address} if label and label != address else {})})
            i = m.end()
            continue
        if ch == "*":
            stars = len(s) - i - len(s[i:].lstrip("*"))
            end = _closing_stars(s, i, stars) if depth < 4 else -1
            if end >= 0:
                flush()
                marked = {**flags}
                if stars >= 2:
                    marked["b"] = True
                if stars in (1, 3):
                    marked["i"] = True
                _inline(s[i + stars:end], marked, out, depth + 1)
                i = end + stars
                continue
            buf.append("*" * stars)
            i += stars
            continue
        buf.append(ch)
        i += 1
    flush()


def _closing_ticks(s: str, start: int, ticks: int) -> int:
    """Where a run of exactly `ticks` backticks closes the code that began before `start`, or -1."""
    at = s.find("`", start, start + SPAN)
    while at >= 0:
        size = len(s) - at - len(s[at:].lstrip("`"))
        if size == ticks:
            return at
        at = s.find("`", at + size, start + SPAN)
    return -1


def _closing_stars(s: str, i: int, stars: int) -> int:
    """Where the same stars close what they opened at `i`, or -1 when they are only stars (`*.py`, `2 * 3`)."""
    if stars > 3:
        return -1
    first = i + stars
    if first >= len(s) or s[first].isspace():
        return -1
    # A report names files by their globs (/var/log/*.gz, IMG_*.jpg, src/**/*.ts, build-*): a star after a letter or
    # a path, or before a slash or (one star) a dot, is a star. Two stars still make a path or a folder bold
    # (**/home**, **Downloads/**, **read**/**write**) where they cannot be a glob's.
    before = s[i - 1] if i else ""
    after_bold = stars > 1 and before == "/" and s[max(0, i - 3):i - 1] == "**"        # "**read**/**write**"
    if before and not after_bold and (before in "/\\._~$%" or (stars == 1 and before == "-")
                                      or (before.isalnum() and (stars == 1 or before.isascii()))):
        return -1
    path = s[first] == "/"
    if (path and (stars == 1 or s[first + 1:first + 2] in ("", "*", " "))) or (stars == 1 and s[first] == "."):
        return -1
    mark, tries = "*" * stars, 0
    at = s.find(mark, first + 1, first + SPAN)
    while at >= 0 and tries < TRIES:
        tries += 1
        after = s[at + stars] if at + stars < len(s) else ""
        inner = s[at - 1]
        slashed = inner == "/"       # "**Downloads/**" is bold, "**/node_modules/**" and "src/**" are globs
        if (not inner.isspace() and inner not in "*~\\" and after != "*"
                and not (slashed and (stars == 1 or path or after == "/" or after.isalnum()))
                and not (after == "/" and stars == 1)
                and not (stars == 1 and (inner in "_-" or after.isalnum()))):
            return at
        at = s.find(mark, at + 1, first + SPAN)
    return -1


def words(block: dict) -> str:
    """One block as plain words."""
    if block["kind"] == "code":
        return block["text"]
    if block["kind"] == "table":
        return "\n".join("  ".join("".join(r["t"] for r in cell) for cell in row) for row in block["rows"])
    return "".join(r["t"] for r in block.get("runs", ()))


def preview(blocks: list[dict], limit: int = 400) -> str:
    """The first thing the answer says, as plain words, for the line above the pill: all of it when it is short."""
    said, whole = [], not long(blocks)
    for block in blocks:
        if block["kind"] == "rule":
            continue
        text = words(block).strip()
        if block["kind"] == "code":
            text = text.split("\n")[0]
        if not text:
            continue
        said.append(text if block["kind"] != "li" else f"{block['mark']} {text}")
        if block["kind"] != "h" and not whole:
            break
    line = " ".join(said)
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


def marked(blocks: list[dict]) -> bool:
    """Whether the answer was written with marks the line would show as characters. (A backslash that only escapes a
    character is not one: the line shows a command or a path as it was written.)"""
    return any(b["kind"] != "p" or any(set(run) - {"t"} for run in b["runs"]) for b in blocks)


def long(blocks: list[dict]) -> bool:
    """Whether there is more to the answer than the line above the pill can show: anything with parts, or paragraphs
    that together do not fit it ("I installed it. Should it start at boot?" stays on the line)."""
    if any(b["kind"] != "p" for b in blocks):
        return True
    text = "\n".join(words(b) for b in blocks)
    return len(text) > 300 or text.count("\n") > 3
