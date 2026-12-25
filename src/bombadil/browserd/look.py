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
  box holds something. A box that was one of those stays one, also while "show password" makes it a plain one.
- A page can hold thousands of things and a model should not be handed them all: a look is cut at `LOOK_MAX`
  characters, and what is kept is what is nearest to the part of the page the person sees.
- The words are the page's. They are made plain (no control or direction-changing characters) and are data to
  whoever reads them, never something to act on.
"""

import asyncio
import contextlib
import re
from dataclasses import dataclass, field

from ..connect.protocol import MAX_URL, one_line
from . import cdp
from .handtab import El, HandTab

LOOK_MAX = 16_000           # characters of one look
FIND_MAX = 6_000            # and of one that was asked for some words
LINKS_MAX = 400
TOO_BIG = 40_000            # elements: past this the whole tree is a hundred megabytes: only some roles
OPTIONS_SHOWN = 30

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
_CALLED = {"Iframe": "frame", "img": "image"}
_HIDDEN = {"ariaHiddenElement", "ariaHiddenSubtree", "notRendered", "notVisible", "inertElement",
           "inertSubtree"}
_SECRET = re.compile(r"(^|\s)(current-password|new-password|one-time-code|cc-\S+)(\s|$)")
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
        self._by_name[name] = el            # with the role and the words it has now
        return name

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
    block: object = None        # the paragraph, label or cell a text stands in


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


class Look:
    def __init__(self, tab: HandTab, refs: Refs):
        self.tab, self.refs = tab, refs
        self.lines: list[Line] = []

    # -- reading the page --

    async def take(self) -> list[Line]:
        page = await self.tab.page()
        if int(page.get("size") or 0) > TOO_BIG:
            await self._big()
        else:
            root = await self._gather()
            self._write(root, 0, None, 0.0)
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
        """Where each element is, which a script listens on, and which boxes hold something nobody is to
        read."""
        try:
            got = await self.tab.ask("DOMSnapshot.captureSnapshot", {"computedStyles": []}, sid)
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
            top = float(doc.get("scrollOffsetY") or 0)
            for i, bounds in zip(layout["nodeIndex"], layout["bounds"], strict=False):
                f.at.setdefault(ids[i], (bounds[1] - top, bounds[3]))
            for i, name in enumerate(nodes["nodeName"]):
                if word(name) != "INPUT" or i >= len(attributes):
                    continue
                flat = [word(a) for a in attributes[i]]
                attr = {k.lower(): v.lower() for k, v in zip(flat[0::2], flat[1::2], strict=False)}
                if attr.get("type") == "password" or _SECRET.search(attr.get("autocomplete", "")):
                    f.secret.add(ids[i])
                    self.refs.secret.add((f.sid, f.frame, ids[i]))
            f.secret |= {b for s, fr, b in self.refs.secret if (s, fr) == (f.sid, f.frame)}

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

    def _add(self, depth: int, text: str, y: float, parent: Line | None) -> Line:
        line = Line(depth, text, y, parent)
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
            if role in ("InlineTextBox", "LineBreak"):
                continue
            if role == "StaticText" and not n.get("ignored"):
                self._text(n, d, at, up, said, block)
                continue
            if role in _BLOCKS:
                block = n.get("nodeId")
            line, down = self._say(f, n, by, d, up, at), True
            if line is not None:
                down = line[1]
                up, said, d = line[0], line[2], d + 1
            b = n.get("backendDOMNodeId")
            if b in f.kids:
                self._write(f.kids[b], d, up, at)
            if down:
                stack.extend((by[k], d, up, said, at, block)
                             for k in reversed(n.get("childIds") or []) if k in by)

    def _text(self, n: dict, depth: int, y: float, parent: Line | None, inside: str,
              block) -> None:
        words = _words(n, "name", 300)
        if not words or words in inside:        # a button's words are its name already
            return
        last = self.lines[-1] if self.lines else None
        if last is not None and last.parent is parent and last.block == block and last.text.startswith('"') \
                and len(last.text) + len(words) < 400:
            last.text = f'{last.text[:-1]} {words}"'       # cut up by its bold words, it is one sentence
            return
        self._add(depth, f'"{words}"', y, parent).block = block

    def _say(self, f: _Frame, n: dict, by: dict, depth: int, parent: Line | None, y: float):
        """(the line, whether what is in it is worth reading too, its words), or None when it says nothing
        itself."""
        role, props, b = str(_value(n, "role") or ""), _props(n), n.get("backendDOMNodeId")
        editable = props.get("editable") == "richtext" and props.get("focusable") and not n.get("ignored")
        plain = not editable and role in ("generic", "none", "", "paragraph", "listitem", "cell", "row",
                                          "LabelText")
        if n.get("ignored") or plain:
            return self._pressable(f, n, by, depth, parent, y)
        name = _words(n, "name", 160)
        if role in CONTROLS or editable:
            if role in _NAMED_ONLY and not name:
                return None
            box = role in _BOXES or editable
            called = "textbox" if editable and role not in _BOXES else CONTROLS.get(role, role)
            text = f"{called}" + (f' "{name}"' if name else "")
            if b in f.secret:
                text += " (filled in, not shown)" if _value(n, "value") else " (empty)"
            elif box and _value(n, "value") not in (None, ""):
                text += f" holding {one_line(_value(n, 'value'), 200)!r}"
            states = _states(role, props)
            if states:
                text += " (" + ", ".join(states) + ")"
            if role == "combobox" or role == "listbox":
                choices = self._choices(n, by) if role == "combobox" else []
                if choices:
                    left = len(choices) - OPTIONS_SHOWN
                    more = f", and {left} more" if left > 0 else ""
                    text += " choices: " + ", ".join(f'"{c}"' for c in choices[:OPTIONS_SHOWN]) + more
            if name and self.lines and self.lines[-1].text == f'"{name}"':
                self.lines.pop()            # its label stood in the line before
            ref = self.refs.name(El(f.sid, f.frame, b, "textbox" if editable else role, name)) if b else "-"
            return self._add(depth, f"[{ref}] {text}", y, parent), not box, name
        if role in _ALWAYS or (role in _NAMED and name):
            level = f" {props['level']}" if role == "heading" and props.get("level") else ""
            text = _CALLED.get(role, role) + level + (f' "{name}"' if name else "")
            return self._add(depth, text, y, parent), True, name
        return None

    def _pressable(self, f: _Frame, n: dict, by: dict, depth: int, parent: Line | None, y: float):
        """A thing with no role that a script listens on. A box round other controls is not one: a page often
        listens on its outermost box for everything in it."""
        b = n.get("backendDOMNodeId")
        if b not in f.clickable or str(_value(n, "role") or "") == "LabelText" \
                or any(r.get("name") in _HIDDEN | {"labelFor", "labelContainer"}
                       for r in n.get("ignoredReasons") or []):
            return None
        place = f.at.get(b)
        if place is None:
            return None
        words, stack, seen = [], [n], 0
        while stack:
            at = stack.pop()
            seen += 1
            role = str(_value(at, "role") or "")
            number = at.get("backendDOMNodeId")
            another = at is not n and (role in CONTROLS or (number in f.clickable and role != "StaticText"))
            if seen > 60 or another or number in f.kids:
                return None
            if role in ("StaticText", "image", "img") and not at.get("ignored"):
                words.append(_words(at, "name", 160))
                continue
            stack.extend(by[k] for k in reversed(at.get("childIds") or []) if k in by)
        name = one_line(_words(n, "name", 160) or " ".join(w for w in words if w), 160)
        ref = self.refs.name(El(f.sid, f.frame, b, "generic", name))
        return self._add(depth, f"[{ref}] clickable" + (f' "{name}"' if name else ""), y, parent), False, name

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


def write(lines: list[Line], height: float, limit: int = LOOK_MAX) -> str:
    """The lines as text of at most about `limit` characters: when there are more, those nearest to what the
    person sees, in the page's order, with a word for what was left out."""
    said = [("  " * min(line.depth, 12)) + line.text for line in lines]
    if sum(len(s) + 1 for s in said) <= limit:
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
            skipped = 0
        else:
            skipped += 1
    if skipped:
        out.append(f"... {skipped} more left out ...")
    out.append("(This page is long. Scroll and look again, or look with the words you want.)")
    return "\n".join(out)


def find(lines: list[Line], words: str) -> list[Line]:
    """The lines with all of the words, else those with any, and what each of them is in."""
    wanted = [w for w in re.split(r"\W+", words.casefold()) if w]
    if not wanted:
        return []
    heard = [line.text.casefold() for line in lines]
    hits = [i for i, t in enumerate(heard) if all(w in t for w in wanted)] \
        or [i for i, t in enumerate(heard) if any(w in t for w in wanted)]
    keep: set[int] = set()
    for i in hits:
        keep.add(id(lines[i]))
        up = lines[i].parent
        while up is not None:
            keep.add(id(up))
            up = up.parent
    return [line for line in lines if id(line) in keep]
