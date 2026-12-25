"""A look at a page: what is on it in words, with a short name (`e12`) for each thing that can be pressed or
filled.

`Look.take(tab)` reads every frame of the page a `HandTab` is on and gives the text the model is shown and the
addresses of the page's links. The names are the hands' way back to an element: `Refs` keeps, for as long as
the hands are on the page, which element each name means.

Why it is shaped this way:

- What is read is what a screen reader is told (Chromium's accessibility tree), so a button is a button
  whatever the page built it from, in frames of other sites and in closed shadow roots too, and what the page
  hides is not there. A thing that is only pressable because a script listens on it has no role there:
  `DOMSnapshot` says which those are.
- A name belongs to one element of one document and is never given twice. A look at the same page gives the
  same names again, so a name from an earlier look goes on working; after the page has gone every one of them
  is refused as old, because Chromium's own numbers start again in the next page and would mean something else
  there.
- What a person typed into a password, card or code box is not in a look, nor how long it is: only whether the
  box holds something. Which boxes those are is the guard's word (`Table.typing`), because few pages mark them
  as they should. A box that was one of those stays one, also while "show password" makes it a plain one.
- Words are left out only where the button, link, box or heading they stand in has said them already. A table
  or a dialog called "5 of 10" says nothing about a 5 inside it.
- Words that are apart on the page are apart in a look: a line for each block, a line for a table's row with
  its cells between bars and a word for an empty one, so that no value passes for that of the next column.
- A page can hold thousands of things and a model should not be handed them all: a look is cut at `LOOK_MAX`
  characters, and what is kept is what is nearest to the part of the page the person sees.
- The words are the page's. They are made plain (no control or direction-changing characters) and are data to
  whoever reads them, never something to act on.
"""

import asyncio
import contextlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..connect.protocol import MAX_URL, one_line
from . import cdp
from .handtab import El, HandTab, called, words_in

LOOK_MAX = 16_000           # characters of one look
FIND_MAX = 6_000            # and of one that was asked for some words
LINKS_MAX = 400
TOO_BIG = 40_000            # elements: past this the whole tree is a hundred megabytes: only some roles
OPTIONS_SHOWN = 30
ROW_MAX = 1200              # characters of a table's row on one line
ROWS_DEEP = 6               # tables in the cells of tables
TEXT_MAX = 300              # of one stretch of the page's words

# What can be pressed or filled, and what it is called in a look.
CONTROLS = {"button": "button", "link": "link", "textbox": "textbox", "searchbox": "searchbox",
            "checkbox": "checkbox", "radio": "radio", "combobox": "combobox", "listbox": "listbox",
            "option": "option", "menuitem": "menuitem", "menuitemcheckbox": "menuitemcheckbox",
            "menuitemradio": "menuitemradio", "tab": "tab", "switch": "switch", "slider": "slider",
            "spinbutton": "number box", "DisclosureTriangle": "toggle", "treeitem": "treeitem",
            "gridcell": "gridcell", "Date": "date box", "DateTime": "date and time box",
            "InputTime": "time box", "ColorWell": "color box", "PopUpButton": "button",
            "ToggleButton": "button"}
_BOXES = {"textbox", "searchbox", "combobox", "spinbutton", "Date", "DateTime", "InputTime", "ColorWell",
          "slider"}
_NAMED_ONLY = {"gridcell"}          # every cell of a sheet is one: with no name it says nothing
# What gives the page its shape. The first group is said even without a name.
_ALWAYS = {"dialog", "alertdialog", "alert", "Iframe"}
_NAMED = {"heading", "image", "img", "status", "navigation", "main", "form", "table", "grid", "region",
          "group", "radiogroup", "tablist", "menu", "toolbar", "list", "article", "search", "tree",
          "progressbar"}
# What words are of one piece in: a label or the next cell of a table does not go on with the sentence before
# it.
_BLOCKS = {"paragraph", "LabelText", "listitem", "cell", "gridcell", "rowheader", "columnheader", "row",
           "term", "definition", "blockquote", "caption", "figcaption", "Legend", "Pre", "Section"}
_CELLS = {"cell", "gridcell", "rowheader", "columnheader", "LayoutTableCell"}
_ROWS = {"row", "LayoutTableRow"}           # (Chromium calls a small table with no headings a layout)
_TABLES = {"table", "grid", "treegrid", "LayoutTable"}
_TITLES = {"caption", "figcaption", "Legend"}       # what these say is the name of what they are in
_CALLED = {"Iframe": "frame", "img": "image"}
_HIDDEN = {"ariaHiddenElement", "ariaHiddenSubtree", "notRendered", "notVisible", "inertElement",
           "inertSubtree"}
_SECRET = re.compile(r"(^|\s)(current-password|new-password|one-time-code|cc-\S+)(\s|$)")
# A code asked for a digit at a time: this many boxes for one character each.
_CODE_BOXES = range(4, 11)
_KEPT = {"INPUT", "TEXTAREA", "SELECT", "TD", "TH"}          # elements whose attributes are looked at
_PICTURES = {"IMG", "svg", "SVG", "CANVAS", "VIDEO"}
_CLOSE = tuple(".,;:!?)")
# On a page that is too big these are asked for one role at a time.
_BIG_ROLES = ("dialog", "alertdialog", "heading", "button", "link", "textbox", "searchbox", "combobox",
              "checkbox", "radio", "switch", "tab", "menuitem")


class Refs:
    """The short names of the elements the hands know."""

    def __init__(self):
        self._count = 0
        self._by_name: dict[str, El] = {}
        self._by_element: dict[tuple, str] = {}
        self.secret: set[tuple] = set()         # boxes that have been a password box: they stay one

    def name(self, el: El) -> str:
        key = (el.sid, el.frame, el.backend)
        name = self._by_element.get(key)
        if name is None:
            self._count += 1
            name = f"e{self._count}"
            self._by_element[key] = name
            self._by_name[name] = el
        return name

    def shown(self, lines: "list[Line]") -> None:
        """These lines were given to the model: from now on their names mean the elements as they are called
        there. One that was left out of a look means what an earlier look said, and `HandTab.is_other` finds
        out when that is not so any more."""
        for line in lines:
            if line.shown:
                self._by_name |= {name: el for name, el in line.els.items() if name in self._by_name}

    def get(self, name: str) -> El | None:
        return self._by_name.get(name)

    def drop(self, frame: str | None) -> None:
        """The elements of one frame are gone, or (None) of every frame."""
        for name, el in list(self._by_name.items()):
            if frame is None or el.frame == frame:
                del self._by_name[name]
                self._by_element.pop((el.sid, el.frame, el.backend), None)
        self.secret = {k for k in self.secret if frame is not None and k[1] != frame}


@dataclass
class Line:
    depth: int
    text: str
    y: float
    parent: "Line | None" = None
    name: str = ""              # what the thing is called
    holds: bool = False         # it is something round other things, like a dialog or a list
    els: dict = field(default_factory=dict)     # the short names in it -> their elements
    shown: bool = False         # it is in the text that was given out
    # Of the page's plain words only: the pieces that stand beside each other, the block the last of them is
    # in, and where that is.
    words: list = field(default_factory=list)
    block: object = None
    middle: float = 0.0
    tall: float = 0.0

    def write(self) -> None:
        self.text = " | ".join(f'"{w}"' for w in self.words)


@dataclass
class _Frame:
    """What one frame gave: its accessibility nodes, what DOMSnapshot says of its elements, and the frames in
    it."""
    sid: str | None
    frame: str
    nodes: list = field(default_factory=list)
    clickable: set = field(default_factory=set)
    at: dict = field(default_factory=dict)          # element -> (its top in the frame's window, its height)
    secret: set = field(default_factory=set)
    order: dict = field(default_factory=dict)       # element -> its place in the document
    attributes: dict = field(default_factory=dict)  # of boxes and cells: element -> {name: value}
    block: dict = field(default_factory=dict)       # words -> the block of the page they stand in
    pictured: set = field(default_factory=set)      # cells with a picture in them
    host: str = ""
    kids: dict = field(default_factory=dict)        # the element that holds a frame -> _Frame


def _value(node: dict, key: str):
    return (node.get(key) or {}).get("value")


def _words(node: dict, key: str, limit: int) -> str:
    return one_line(_value(node, key), limit)


def _props(node: dict) -> dict:
    return {p["name"]: (p.get("value") or {}).get("value") for p in node.get("properties") or []}


def _states(role: str, props: dict) -> list[str]:
    out = [word for key, word in (("disabled", "disabled"), ("required", "required"),
                                  ("readonly", "read-only"), ("focused", "focused")) if props.get(key)]
    if "checked" in props:
        checked = str(props["checked"]).lower()
        out.append({"true": "checked", "mixed": "partly checked"}.get(checked, "not checked"))
    if str(props.get("pressed")).lower() == "true":
        out.append("pressed")
    if props.get("expanded") is not None:
        out.append("open" if props["expanded"] else "closed")
    if props.get("selected") and role != "gridcell":
        out.append("selected")
    if props.get("hasPopup") == "menu" and role != "combobox":
        out.append("opens a menu")
    return out


def _apart(words: str, said: str) -> bool:
    """Are these words not in what was said, or only as a piece of a number ("5" of "15 messages")?"""
    at = said.find(words)
    while at >= 0:
        before, after = said[max(0, at - 2):at], said[at + len(words):at + len(words) + 2]
        if not (words[0].isdigit() and re.search(r"\d[.,:]?$", before)
                or words[-1].isdigit() and re.match(r"[.,:]?\d", after)):
            return False
        at = said.find(words, at + 1)
    return True


class Look:
    """One look. `secret(about)` says whether what a box holds is for nobody to read, from what is known of
    the box (as leaving.Target names it)."""

    def __init__(self, tab: HandTab, refs: Refs, secret=lambda about: False):
        self.tab, self.refs, self.secret = tab, refs, secret
        self.lines: list[Line] = []
        self._breaks = 0                    # line breaks so far: words after one begin anew
        self._numbers: list[str] = []       # long numbers from boxes nobody is to read
        self._spans: dict[int, int] = {}    # column -> how many more rows a cell above reaches into
        self._deep = 0

    # -- reading the page --

    async def take(self) -> list[Line]:
        page = await self.tab.page()
        if int(page.get("size") or 0) > TOO_BIG:
            await self._big()
        else:
            root = await self._gather()
            self._write(root, 0, None, 0.0)
        for number in self._numbers:            # a card number is often drawn a second time, on a card
            digits = re.compile(r"[\s-]*".join(map(re.escape, number)))
            for line in self.lines:
                line.text = digits.sub("(not shown)", line.text)
        return self.lines

    async def links(self) -> list[str]:
        out: dict[str, None] = {}
        for sid, frame in await self.tab.frames():
            with contextlib.suppress(cdp.Failed, cdp.Timeout):
                for url in await self.tab.run("links", {"max": LINKS_MAX, "long": MAX_URL}, frame, sid) or []:
                    out.setdefault(str(url))
        return list(out)[:LINKS_MAX]

    async def _gather(self) -> _Frame:
        frames = await self.tab.frames()
        got = {frame: _Frame(sid, frame) for sid, frame in frames}
        await asyncio.gather(*(self._layout([f for f in got.values() if f.sid == sid], sid)
                               for sid in dict.fromkeys(sid for sid, _ in frames)))
        await asyncio.gather(*(self._tree(f) for f in got.values()))
        for frame, f in got.items():
            if frame == self.tab.main:
                continue
            above, own = self.tab.parents.get(f.sid, (None, "")) if f.sid is not None else (None, "")
            parent = above if own == frame else f.sid       # a session's own frame is in the one above
            with contextlib.suppress(cdp.Failed, KeyError):
                owner = (await self.tab.ask("DOM.getFrameOwner", {"frameId": frame}, parent))["backendNodeId"]
                holder = next((g for g in got.values() if g.sid == parent and owner in g.order), None)
                if holder is not None and holder is not f:
                    holder.kids[owner] = f
        return got.get(self.tab.main) or _Frame(None, self.tab.main)

    async def _layout(self, frames: list[_Frame], sid: str | None) -> None:
        """Where each element is, which a script listens on, which block of the page words stand in, and which
        boxes hold something nobody is to read."""
        try:
            got = await self.tab.ask("DOMSnapshot.captureSnapshot", {"computedStyles": ["display"]}, sid)
        except (cdp.Failed, cdp.Timeout):
            return
        said = got.get("strings") or []

        def word(i):
            return said[i] if isinstance(i, int) and 0 <= i < len(said) else ""
        by = {f.frame: f for f in frames}
        for doc in got.get("documents") or []:
            f = by.get(word(doc.get("frameId")))
            if f is None:
                continue
            nodes, layout = doc["nodes"], doc["layout"]
            ids, attributes = nodes["backendNodeId"], nodes.get("attributes") or []
            f.order = {b: i for i, b in enumerate(ids)}
            f.clickable = {ids[i] for i in (nodes.get("isClickable") or {}).get("index") or []}
            with contextlib.suppress(ValueError):
                f.host = (urlsplit(word(doc.get("documentURL"))).hostname or "").lower()
            top = float(doc.get("scrollOffsetY") or 0)
            blocks = set()
            styles = layout.get("styles") or [()] * len(layout["nodeIndex"])
            for i, bounds, style in zip(layout["nodeIndex"], layout["bounds"], styles, strict=False):
                f.at.setdefault(ids[i], (bounds[1] - top, bounds[3]))
                if style and not word(style[0]).startswith(("inline", "contents", "ruby")):
                    blocks.add(i)
            above = nodes.get("parentIndex") or [-1] * len(ids)
            kinds = nodes.get("nodeType") or [1] * len(ids)
            inside, ones = [-1] * len(ids), []      # (a parent comes before what is in it)
            for i, name in enumerate(nodes["nodeName"]):
                up = above[i] if 0 <= above[i] < i else -1
                inside[i] = i if i in blocks and kinds[i] == 1 else inside[up] if up >= 0 else -1
                if kinds[i] == 3:
                    f.block[ids[i]] = inside[i]
                    continue
                name = word(name)
                if name in _PICTURES and f.at.get(ids[i], (0, 0))[1] > 1:
                    while up >= 0 and word(nodes["nodeName"][up]) not in ("TD", "TH"):
                        up = above[up]
                    if up >= 0:
                        f.pictured.add(ids[up])
                if name not in _KEPT or i >= len(attributes):
                    continue
                flat = [word(a) for a in attributes[i]]
                attr = {k.lower(): v for k, v in zip(flat[0::2], flat[1::2], strict=False)}
                f.attributes[ids[i]] = attr = {**attr, "tag": name.lower()}
                if name == "INPUT" and attr.get("maxlength") == "1":
                    ones.append(ids[i])
                if attr.get("type", "").lower() == "password" or (
                        _SECRET.search(attr.get("autocomplete", "").lower())):
                    self._hide(f, ids[i])
            for b in ones if len(ones) in _CODE_BOXES else ():
                self._hide(f, b)
            f.secret |= {b for s, fr, b in self.refs.secret if (s, fr) == (f.sid, f.frame)}

    def _hide(self, f: _Frame, b: int) -> None:
        f.secret.add(b)
        self.refs.secret.add((f.sid, f.frame, b))

    async def _tree(self, f: _Frame) -> None:
        with contextlib.suppress(cdp.Failed, cdp.Timeout):
            tree = await self.tab.ask("Accessibility.getFullAXTree", {"frameId": f.frame}, f.sid)
            f.nodes = tree.get("nodes") or []

    async def _big(self) -> None:
        """A page too big for its whole tree: its controls and headings, one kind at a time, in the page's
        order."""
        f = _Frame(None, self.tab.main)
        await self._layout([f], None)
        root = (await self.tab.ask("DOM.getDocument", {"depth": 0}))["root"]["backendNodeId"]
        for role in _BIG_ROLES:
            with contextlib.suppress(cdp.Failed, cdp.Timeout):
                f.nodes += (await self.tab.ask("Accessibility.queryAXTree",
                                               {"backendNodeId": root, "role": role},
                                               timeout=15.0)).get("nodes") or []
        f.nodes.sort(key=lambda n: f.order.get(n.get("backendDOMNodeId"), 1 << 40))
        by = {n["nodeId"]: n for n in f.nodes}
        for n in f.nodes:
            if not n.get("ignored"):
                self._say(f, {**n, "childIds": []}, by, 0, None, 0.0)

    # -- writing it down --

    def _add(self, depth: int, text: str, y: float, parent: Line | None, name: str = "",
             holds: bool = False) -> Line:
        line = Line(depth, text, y, parent, name, holds)
        self.lines.append(line)
        return line

    def _write(self, f: _Frame, depth: int, parent: Line | None, top: float) -> None:
        by = {n["nodeId"]: n for n in f.nodes}
        if f.nodes:
            self._walk(f, f.nodes[0], by, depth, parent, "", top, top)

    def _walk(self, f: _Frame, node: dict, by: dict, depth: int, parent: Line | None, inside: str, y: float,
              top: float) -> None:
        # Not by recursion: a page can be nested deeper than Python goes.
        stack = [(node, depth, parent, inside, y, None)]
        while stack:
            n, d, up, said, at, block = stack.pop()
            place = f.at.get(n.get("backendDOMNodeId"))
            at = top + place[0] if place else at
            role = str(_value(n, "role") or "")
            if role == "LineBreak":
                self._breaks += 1
            if role in ("InlineTextBox", "LineBreak"):
                continue
            if role == "StaticText" and not n.get("ignored"):
                self._text(f, n, d, at, up, said, block)
                continue
            if role in _ROWS and not n.get("ignored") and self._row(f, n, by, d, up, at, top, said):
                continue
            if role in _BLOCKS:
                block = n.get("nodeId")
            if role in _TABLES:
                self._spans = {}
            if role in _TITLES and up is not None:
                said = f"{said} {up.name}"
            line, down = self._say(f, n, by, d, up, at), True
            if line is not None:
                down = line[1]
                up, said, d = line[0], said if line[2] is None else line[2], d + 1
            b = n.get("backendDOMNodeId")
            if b in f.kids:
                self._write(f.kids[b], d, up, at)
            if down:
                stack.extend((by[k], d, up, said, at, block)
                             for k in reversed(n.get("childIds") or []) if k in by)

    def _text(self, f: _Frame, n: dict, depth: int, y: float, parent: Line | None, inside: str,
              block) -> None:
        b = n.get("backendDOMNodeId")
        whole, tall = str(_value(n, "name") or ""), f.at.get(b, (0.0, 0.0))[1]
        # A line break is only there where the page draws it, in a message or in code.
        lines = whole.split("\n") if tall else [whole]
        tall /= len(lines)
        for i, line in enumerate(lines):
            self._breaks += i > 0
            words = one_line(line, TEXT_MAX + 1)
            if len(words) > TEXT_MAX:
                words = words[:TEXT_MAX - 1].rstrip() + "…"
            if words and _apart(words, inside):         # a button's words are its name already
                self._put(words, depth, y + tall * (i + 0.5), tall, parent,
                          (block, f.block.get(b), self._breaks))

    def _put(self, words: str, depth: int, middle: float, tall: float, parent: Line | None, block) -> None:
        """Words go on with the ones before them in the same block, stand beside them when the page draws them
        side by side, or begin a line."""
        last = self.lines[-1] if self.lines else None
        if last is None or not last.words or last.parent is not parent or len(last.text) + len(words) > 400:
            last = self._add(depth, "", middle - tall / 2, parent)
            last.words.append(words)
        elif last.block == block:               # cut up by its bold words, it is one sentence
            last.words[-1] += words if words.startswith(_CLOSE) else f" {words}"
        elif abs(middle - last.middle) * 2 < min(tall, last.tall):
            last.words.append(words)            # beside each other: a name and its price
        else:
            last = self._add(depth, "", middle - tall / 2, parent)
            last.words.append(words)
        last.block, last.middle, last.tall = block, middle, tall
        last.write()

    def _unsay(self, name: str) -> None:
        """The words right before a box or a button are its label when they are its name: once is enough."""
        whole, end = "".join(name.split()), ""
        for k in range(1, 7):
            line = self.lines[-k] if k <= len(self.lines) else None
            if line is None or not line.words:
                return
            for i in reversed(range(len(line.words))):
                end = "".join(line.words[i].split()) + end
                if end == whole:
                    del line.words[i:], self.lines[len(self.lines) - k + 1:]
                    line.write()
                    if not line.words:
                        self.lines.pop()
                    return
                if not whole.endswith(end):
                    return

    def _row(self, f: _Frame, n: dict, by: dict, depth: int, parent: Line | None, y: float, top: float,
             said: str) -> bool:
        """A table's row on one line, its cells between bars. A row a script listens on can be pressed, also
        when there are buttons in it: that is how a list of mails or files opens one. False when it is not
        made of cells: then what is in it is read as anywhere else."""
        cells, todo = [], [by[k] for k in reversed(n.get("childIds") or []) if k in by]
        while todo:
            at = todo.pop()
            role = str(_value(at, "role") or "")
            if role in _CELLS and not at.get("ignored"):
                cells.append(at)
            elif role in ("generic", "none", "") and at.get("backendDOMNodeId") not in f.kids:
                todo.extend(by[k] for k in reversed(at.get("childIds") or []) if k in by)
            else:
                return False
        b = n.get("backendDOMNodeId")
        pressed = b in f.clickable and b in f.at
        loose = _value(n, "role") != "row" and not pressed          # it may only be how the page is laid out
        if not cells or self._deep >= ROWS_DEEP or (loose and len(cells) < 2):
            return False
        line, before, spans = Line(depth, "row", y, parent, holds=True), self.lines, self._spans
        got: list[tuple[str, list[Line]]] = []          # (what is said of the cell itself, what is in it)
        self._deep += 1
        try:
            for cell in cells:
                while spans.get(len(got), 0) > 0:
                    got.append(("(as above)", []))
                at = cell.get("backendDOMNodeId")
                self.lines, self._spans = [], {}
                self._walk(f, cell, by, depth + 1, line, said, y, top)
                attr = f.attributes.get(at) or {}
                wide, high = (_count(attr.get(k)) for k in ("colspan", "rowspan"))
                note = "" if self.lines else "(picture)" if at in f.pictured else "(empty)"
                if wide > 1:
                    note = f"{note} (over {wide} columns)".strip()
                for column in range(len(got), len(got) + wide):
                    spans[column] = high
                got.append((note, self.lines))
                got.extend([("", [])] * (wide - 1))
            while spans.get(len(got), 0) > 0:
                got.append(("(as above)", []))
        finally:
            self.lines, self._spans = before, {c: left - 1 for c, left in spans.items() if left > 1}
            self._deep -= 1
        if not any(lines or note.startswith("(p") for note, lines in got):
            return True                                 # nothing in it at all
        said_of = []
        for note, lines in got:
            whole = " ".join([*(at.text for at in lines), note]).strip()
            if whole in ("(empty)", "(as above)") and said_of and said_of[-1][0] == whole:
                said_of[-1][1] += 1
            elif whole:
                said_of.append([whole, 1])
        if pressed:
            line.name = called(n, by)
            line.text = f"[{self._ref(line, El(f.sid, f.frame, b, 'generic', line.name))}] clickable row"
        text = line.text + ": " + " | ".join(w if n == 1 else f"({n} {w[1:]}" for w, n in said_of)
        if len(text) <= ROW_MAX and not any(at.holds for _, lines in got for at in lines):
            line.text = text
            for at in (at for _, lines in got for at in lines):
                line.els |= at.els
            self.lines.append(line)
            return True
        if loose:                                       # a page in columns: they are read one by one
            for at in (at for _, lines in got for at in lines):
                at.depth, at.parent = at.depth - 1, parent if at.parent is line else at.parent
                self.lines.append(at)
            return True
        self.lines.append(line)
        for note, lines in got:                         # too much for one line
            self.lines += lines
            if note:
                self._add(depth + 1, note, y, line)
        return True

    def _say(self, f: _Frame, n: dict, by: dict, depth: int, parent: Line | None, y: float):
        """(the line, whether what is in it is worth reading too, what has been said of it by that: None when
        it is only round it), or None when it says nothing itself."""
        role, props, b = str(_value(n, "role") or ""), _props(n), n.get("backendDOMNodeId")
        # (where the whole document is an editor it is the body that is written in)
        editable = (props.get("editable") == "richtext" and props.get("focusable") and not n.get("ignored")
                    and role != "RootWebArea")
        plain = not editable and role in ("generic", "none", "", "paragraph", "listitem", "cell", "row",
                                          "LabelText")
        if n.get("ignored") or plain:
            return self._pressable(f, n, by, depth, parent, y)
        name = _words(n, "name", 160)
        if role in CONTROLS or editable:
            if role in _NAMED_ONLY and not name:
                return None
            box = role in _BOXES or editable
            kind = "textbox" if editable and role not in _BOXES else CONTROLS.get(role, role)
            text = f"{kind}" + (f' "{name}"' if name else "")
            value = _value(n, "value")
            if editable and value is None:          # (a document in design mode has no value)
                value = words_in(n, by)
            if b not in f.secret and box and value not in (None, "") and self.secret(
                    self._known(f, b, role, name, props, editable)):
                self._hide(f, b)
            if b in f.secret:
                text += " (filled in, not shown)" if value else " (empty)"
                self._forget(str(value or ""), parent)
            elif box and one_line(value):
                text += f" holding {one_line(value, 200)!r}"
            states = _states(role, props)
            if states:
                text += " (" + ", ".join(states) + ")"
            if role == "combobox" or role == "listbox":
                choices = self._choices(n, by) if role == "combobox" else []
                if choices:
                    left = len(choices) - OPTIONS_SHOWN
                    more = f", and {left} more" if left > 0 else ""
                    text += " choices: " + ", ".join(f'"{c}"' for c in choices[:OPTIONS_SHOWN]) + more
            if name:
                self._unsay(name)
            line = self._add(depth, "", y, parent, name)
            ref = self._ref(line, El(f.sid, f.frame, b, "textbox" if editable else role, name)) if b else "-"
            line.text = f"[{ref}] {text}"
            return line, not box, name
        if role in _ALWAYS or (role in _NAMED and name):
            level = f" {props['level']}" if role == "heading" and props.get("level") else ""
            text = _CALLED.get(role, role) + level + (f' "{name}"' if name else "")
            alone = role in ("heading", "image", "img")
            return self._add(depth, text, y, parent, name, not alone), True, name if alone else None
        return None

    def _known(self, f: _Frame, b, role: str, name: str, props: dict, editable) -> dict:
        """What the guard goes by to say what a box asks for, as far as a look knows it."""
        attr = f.attributes.get(b) or {}
        return {"host": f.host, "role": role, "name": name, "tag": attr.get("tag", ""),
                "input_type": attr.get("type", "").lower() if attr.get("tag") == "input" else "",
                "autocomplete": attr.get("autocomplete", "").lower(), "editable": True,
                "ident": one_line(" ".join(filter(None, map(attr.get, ("name", "id", "placeholder")))), 200),
                "multiline": bool(editable or attr.get("tag") == "textarea" or props.get("multiline"))}

    def _forget(self, value: str, parent: Line | None) -> None:
        """What a box holds that nobody is to read is not in the name of what is round it either."""
        bare = "".join(value.split())
        if not bare or not bare.strip("\u2022*"):
            return
        while parent is not None:
            parent.text, parent = parent.text.replace(one_line(value), "(not shown)"), parent.parent
        number = re.sub(r"[\s-]", "", value)
        if sum(ch.isdigit() for ch in number) >= 12:
            self._numbers.append(number)

    def _pressable(self, f: _Frame, n: dict, by: dict, depth: int, parent: Line | None, y: float):
        """A thing with no role that a script listens on. A box round other controls is not one: a page often
        listens on its outermost box for everything in it. (A table's row is: see `_row`.)"""
        b = n.get("backendDOMNodeId")
        if b not in f.clickable or str(_value(n, "role") or "") == "LabelText" \
                or any(r.get("name") in _HIDDEN | {"labelFor", "labelContainer"}
                       for r in n.get("ignoredReasons") or []):
            return None
        place = f.at.get(b)
        if place is None:
            return None
        stack, seen = [n], 0
        while stack:
            at = stack.pop()
            seen += 1
            role = str(_value(at, "role") or "")
            number = at.get("backendDOMNodeId")
            another = at is not n and (role in CONTROLS or (number in f.clickable and role != "StaticText"))
            if seen > 60 or another or number in f.kids:
                return None
            if role not in ("StaticText", "image", "img") or at.get("ignored"):
                stack.extend(by[k] for k in reversed(at.get("childIds") or []) if k in by)
        name = called(n, by)
        line = self._add(depth, "", y, parent, name)
        ref = self._ref(line, El(f.sid, f.frame, b, "generic", name))
        line.text = f"[{ref}] clickable" + (f' "{name}"' if name else "")
        return line, False, name

    def _ref(self, line: Line, el: El) -> str:
        name = self.refs.name(el)
        line.els[name] = el
        return name

    @staticmethod
    def _choices(n: dict, by: dict) -> list[str]:
        out, stack = [], [n]
        while stack and len(out) < 500:
            at = stack.pop()
            if at is not n and str(_value(at, "role") or "") == "option":
                out.append(_words(at, "name", 60))
                continue
            stack.extend(by[k] for k in reversed(at.get("childIds") or []) if k in by)
        return out


def _count(value) -> int:
    """How many rows or columns a cell takes, as the page's attribute says it."""
    return min(int(value), 100) if value and re.fullmatch(r"[1-9][0-9]{0,3}", value) else 1


def write(lines: list[Line], height: float, limit: int = LOOK_MAX) -> str:
    """The lines as text of at most about `limit` characters: when there are more, those nearest to what the
    person sees, in the page's order, with a word for what was left out."""
    said = [("  " * min(line.depth, 12)) + line.text for line in lines]
    if sum(len(s) + 1 for s in said) <= limit:
        for line in lines:
            line.shown = True
        return "\n".join(said)

    def away(i):
        y = lines[i].y
        return -y if y < 0 else max(0.0, y - height)
    keep, room = set(), limit
    for i in sorted(range(len(lines)), key=lambda i: (away(i), i)):
        if room - len(said[i]) - 1 < 0:
            break
        room -= len(said[i]) + 1
        keep.add(i)
    out, skipped = [], 0
    for i, s in enumerate(said):
        if i in keep:
            if skipped:
                out.append(f"... {skipped} more left out ...")
            out.append(s)
            lines[i].shown = True
            skipped = 0
        else:
            skipped += 1
    if skipped:
        out.append(f"... {skipped} more left out ...")
    out.append("(This page is long. Scroll and look again, or look with the words you want.)")
    return "\n".join(out)


def find(lines: list[Line], words: str) -> list[Line]:
    """The lines with all of the words, else those with any, what each of them is in, and the words right
    before and after words (who said it, what the number is of)."""
    wanted = [w for w in re.split(r"\W+", words.casefold()) if w]
    if not wanted:
        return []
    heard = [line.text.casefold() for line in lines]
    hits = [i for i, t in enumerate(heard) if all(w in t for w in wanted)] \
        or [i for i, t in enumerate(heard) if any(w in t for w in wanted)]
    keep: set[int] = set()
    for i in hits:
        keep.add(id(lines[i]))
        if lines[i].words:
            keep |= {id(at) for at in lines[max(0, i - 1):i + 2] if at.words and at.parent is lines[i].parent}
        up = lines[i].parent
        while up is not None:
            keep.add(id(up))
            up = up.parent
    return [line for line in lines if id(line) in keep]
