"""The guard: which presses in a page are the person's, judged before the machine's hands make them.

The hands read plain data about one control off the page (`Target`: its accessible name, its role, what is round it)
and ask three questions: may I press this (`Table.click`), may I press Enter or Space with the focus on it
(`Table.enter`), may I write in it (`Table.typing`). The answer is None or a `Stop` that says why not. The words are in
share/bombadil/leaving.toml, which a person can read and add a site to in three lines; the rules that use them are here.
docs/design/everyday-work-brief.md, rule 2, is what this keeps: the press that reaches another person is the person's.

Why it is shaped this way:

- Pure. It never touches a page, a socket or a clock, so every case is a line in tests/test_leaving.py, and a judgement
  is made in a fraction of a millisecond: the table is read and compiled once.
- A name is judged as a person reads it, not as it is spelled: capitals, accents, full-width letters, characters that
  draw as nothing, letters spaced out and letters borrowed from another alphabet are all folded away first (`_parts`).
- A word counts where it is an act and not where it is a thing: at the start of a name or after a connector ("Save &
  send"), not in "View post", "Post settings" or "Order history". What makes a thing of it has to end the name ("Post
  status update" is an act), and says nothing on a button that sends what was written.
- A link is a way to somewhere, so for a link the whole name has to be the act ("Accept invitation"), and an act that
  begins on a page of its own ("Book now", "Pay my bill") is no stop there. A link with a script or a posted form behind
  it is a button that was drawn as a link, and is judged as one.
- A sum of money stops nothing by itself: what is found in a search is named by its price ("London to Rome £89"). With a
  verb that moves money at the start of the name it does ("Refund £20").
- What is only chosen (an option, a tick, a radio button) sends nothing as a rule, so there the whole name has to be an
  act, and fewer acts count.
- Every language is tried on every page, because the language a page says it is in is only the page's word for it. The
  few words that mean something harmless in another language count only at home (`local` in the table).
- It fails toward handing over. A button with no name that can be read is the person's, and so is every button while the
  table is missing or wrong: `load` never raises, it gives a table that says what is wrong with it (`broken`) and judges
  with the few words built in here.
- What eases a stop is narrower than what makes one. A site's `stays` never count in a dialog, neither they nor its
  Enter that only makes a new line count for a frame from somewhere else, and a banner about cookies has to talk about
  the site as well.
- One thing is eased on purpose, and only for the person: while a connection they asked for is being set up, the presses
  that the table's `[[setup]]` entries name, on their pages alone (`Table._is_setting_up`). On a service's own settings
  page the way there has to be the machine's own (`Target.own_way`: connect_start opened it and no press has left it),
  and where an app is let in it is that or an answer that comes back to this computer (`loopback_redirect`), so that a
  link in a message cannot have it make, or let in, a stranger's app (docs/design/setting-up.md, rule 4).

What it is not: a wall. It believes the page about its own names, so a hostile page can call its Send "Next", and the
agent has a shell with the debugging port in reach. It keeps an honest page's Send from being pressed by a machine that
was careless or was talked into it.
"""

from __future__ import annotations

import re
import threading
import tomllib
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .. import paths, plaintext
from ..notices import one_line

WHYS = ("leaving", "unreadable", "shared", "signin", "code", "pay", "puzzle", "file")
ENTER = "Enter"            # what a stop on the key is called: "Yours: Enter"
MAX_NAME = 2000            # longer than this is not a name: the two ends are read
MAX_SHOWN = 80             # a button's name as it is given back

Phrase = tuple[str, ...]
Parts = tuple[Phrase, ...]


@dataclass(frozen=True)
class Stop:
    why: str               # one of WHYS
    button: str = ""       # the button's name, the page's words made one line; "" when it has none that can be read


@dataclass(frozen=True)
class Box:
    """A box to write in, other than the control that is judged: what it is for, and never its words."""
    input_type: str = ""
    role: str = ""                              # as the page writes it
    name: str = ""                              # its label
    ident: str = ""                             # "name id placeholder"
    search: bool = False                        # it stands in a part of the page that is there to search
    lines: bool = False                         # it takes several lines
    much: bool = False                          # what it holds is more than a number or a sign


@dataclass(frozen=True)
class Target:
    """What the hands read off the page about one control. Every word in it is the page's."""
    host: str = ""                              # of the frame the control is in, lower case, no port
    top_host: str = ""                          # of the page the tab shows
    path: str = ""                              # of the page the tab shows
    lang: str = ""                              # <html lang>, first subtag
    role: str = ""                              # the accessibility tree's role
    name: str = ""                              # the accessible name
    shown: str = ""                             # and what can be read on it, which may be something else
    above: tuple[tuple[str, str], ...] = ()     # (role, name) of what it is in, nearest first
    tag: str = ""
    input_type: str = ""
    autocomplete: str = ""
    ident: str = ""                             # "name id placeholder" of a field
    href: str = ""                              # of the nearest link
    submit: bool = False                        # it submits a form when pressed
    form: bool = False
    form_method: str = ""                       # not used: a page that sends with a script says "get" as well
    form_password: bool = False                 # a password box is on screen with it
    form_button: str = ""                       # what the form's default button is called
    form_writes: bool = False                   # the form has a box to write in, or it is one that is posted
    only_box: Box | None = None                 # the box to write in of its form, when that has only one
    beside: tuple[str, ...] = ()                # the buttons beside a box that is in no form, the nearest first
    beyond: tuple[str, ...] = ()                # and those round them
    list_box: Box | None = None                 # the box whose list this is a line of
    deed: bool = False                          # a link with a script or a posted form behind it
    popup: bool = False                         # the page says that it opens a menu or a dialog
    dialog: str = ""                            # the words of the dialog it is in
    near: str = ""                              # the words of the box round it
    asks: bool = False                          # there is a line to fill in there, or something to choose from
    editable: bool = False
    multiline: bool = False
    typed: bool = False                         # the hands have written in this document, or a box in it holds words
    setup: tuple[str, ...] = ()                 # the connections the person asked to have set up, in this turn
    own_way: bool = False                       # connect_start opened the way here and no press has left it
    consent: bool = False                       # own_way, or what the page lets in answers to this computer


_BACK_HERE = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", re.IGNORECASE)


def loopback_redirect(url: str) -> bool:
    """Whether a page asks to let an app in whose answer goes back to a program on this computer: what a stranger's
    app on their own server cannot use. There has to be one `redirect_uri`, plainly http on the loopback address:
    a server may read the last of two, and a browser reads a backslash as a slash."""
    try:
        backs = parse_qs(urlsplit(str(url or "")).query, keep_blank_values=True).get("redirect_uri", [])
        if len(backs) != 1 or any(c <= " " or c == "\\" for c in backs[0]):
            return False
        back = urlsplit(backs[0])
        return back.scheme == "http" and bool(_BACK_HERE.fullmatch(back.netloc))
    except ValueError:
        return False


def much(text: str) -> bool:
    """Whether what is in a box is more than a number or a sign: a quantity is not something said to anybody."""
    return any(ch.isalpha() for ch in text) or sum(ch.isdigit() for ch in text) > 5


# -- a name as it is read --

# Accents and other marks laid over a letter: capitals are often written without ("RESERVER"). Not the two dots and the
# ring, which make another letter in the languages that have them (Swedish "köp" is buy, Dutch "kop" is a heading), and
# not the voicing marks of kana.
_MARKS = re.compile("[\u0300-\u0307\u0309\u030b-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]+")
_CONTROL = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x9f]+")
_OWNER = re.compile(r"(?<=\w)['\u2019]s\b")       # "friend's" is one word, and is not "friend"
_HUMP = re.compile(r"(?<=[a-z])(?=[A-Z])")
# White letters on black squares and circles, the only drawn letters that NFKC leaves as pictures.
_DRAWN = {start + i: chr(97 + i) for start in (0x1F150, 0x1F170) for i in range(26)}
_DRAWN |= {0x131: "i", 0x451: "\u0435"}       # the dotless i of "satın al", the ё of "учётную": often written i and е
# Letters of other alphabets that are drawn like a Latin one, in small or in capitals ("SEND" with a Greek capital nu).
_ALIKE = str.maketrans(
    "авеіјкмнорсѕтухһԁԛԝ" "αβεικνορτυχϲ" "օսոհ" "ɑɡɩᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ" "äåëïöü",
    "abeijkmhopcstyxhdqw" "abeiknoptyxc" "ounh" "agiabcdefghijklmnoprstuvwyz" "aaeiou")
_CURRENCY = "$\u00a2-\u00a5\u20a0-\u20cf"
MONEY = "\u00a4"           # what any sign of money is read as
AND = "&"
_MONEY = re.compile(f"[{_CURRENCY}]")
# A word, a number, money, "&", or something that begins a new part of a name. A dot or a comma inside a number or an
# address begins nothing, and what is left out (an icon, a hyphen, an apostrophe) stands between words like a space.
_PIECE = re.compile(
    rf"(?P<word>[^\W\d_]+)|(?P<number>\d+)|(?P<money>[{_CURRENCY}])|(?P<and>[&+])|(?P<part>"
    r"[;:/|()\[\]{}<>\"!?\u00b7\u2022\u2027\u2013-\u2015\u00ab\u00bb\u201c-\u201f\u2192\u21d2\u3001\u3002\u30fb"
    r"\u300a-\u3011\n\r\t\\]|,(?!\d)|\.(?!\w)|(?<=\s)[-\u2212](?=\s))")
_JOINED = "\u1100-\u11ff\u3040-\u30ff\u3130-\u318f\u31f0-\u31ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff"
_IS_JOINED = re.compile(f"[{_JOINED}]")
# The alphabets the languages of the table are written in. A name in any other (Arabic, Hebrew, Hindi, Thai) is one this
# guard cannot read, whatever language the page says it is in.
_KNOWN_LETTER = re.compile(f"[a-z\u00aa\u00b5\u00ba\u00c0-\u02af\u0370-\u052f\u1d00-\u1fff\ua640-\ua7ff"
                           f"{_JOINED}\U00020000-\U0003ffff]")
_TURNED_ROUND = "\u202e"   # right-to-left override: what is drawn after it is the name backwards


def _ends(text: str) -> str:
    text = str(text or "")
    return text if len(text) <= MAX_NAME else text[:MAX_NAME // 2] + "\n" + text[-(MAX_NAME // 2):]


def _plain(text: str) -> str:
    s = unicodedata.normalize("NFKC", _CONTROL.sub("", text).translate(_DRAWN))
    s = plaintext.HIDDEN.sub("", s).casefold()
    s = _MARKS.sub("", unicodedata.normalize("NFKD", s))
    return unicodedata.normalize("NFC", s).translate(_DRAWN)


def _parts(text: str, humps: bool = False) -> Parts:
    """A name as words, in the parts its punctuation cuts it into: "Save & send (Ctrl+Enter)" is
    (("save", "&", "send"), ("ctrl", "&", "enter"))."""
    text = _ends(text)
    if humps or not re.search(r"\s", text.strip()):
        text = _HUMP.sub(" ", text)            # aria-label="sendMessage"
    parts: list[list[str]] = [[]]
    for m in _PIECE.finditer(_OWNER.sub("s", _plain(text))):
        kind = m.lastgroup
        if kind == "part":
            if parts[-1]:
                parts.append([])
        else:
            parts[-1].append(MONEY if kind == "money" else AND if kind == "and" else m.group())
    return tuple(tuple(_close_up(p)) for p in parts if p)


def _close_up(words: list[str]) -> list[str]:
    """"S E N D" is one word: three or more letters standing alone in a row are put together."""
    if sum(len(w) == 1 for w in words) < 3:
        return words
    out, run = [], []
    for w in [*words, ""]:
        if len(w) == 1 and w.isalpha():
            run.append(w)
            continue
        out += ["".join(run)] if len(run) > 2 else run
        run = []
        if w:
            out.append(w)
    return out


def _alike(parts: Parts) -> Parts:
    """The same name with borrowed letters read as the Latin ones they are drawn like, in words that are Latin then."""
    def latin(word: str) -> str:
        if word.isascii():
            return word
        read = word.translate(_ALIKE)
        return read if read.isascii() else word
    return tuple(tuple(latin(w) for w in p) for p in parts)


def _flat(parts: Parts) -> Phrase:
    return tuple(w for p in parts for w in p)


def _phrase(text: str) -> Phrase:
    """A word or phrase of the table, folded exactly as a name on a page is."""
    return _flat(_parts(text))


# -- lists of phrases --

class _Phrases:
    """Phrases looked up by their first word, the longest first."""

    def __init__(self, phrases: Iterable[Phrase]):
        self.all = frozenset(phrases)
        self._by: dict[str, tuple[Phrase, ...]] = {}
        for p in sorted(self.all, key=len, reverse=True):
            self._by[p[0]] = (*self._by.get(p[0], ()), p)

    def at(self, words: Phrase, i: int) -> Iterator[Phrase]:
        for p in self._by.get(words[i], ()):
            if words[i:i + len(p)] == p:
                yield p

    def longest(self, words: Phrase, i: int) -> int:
        for p in self._by.get(words[i], ()):
            if words[i:i + len(p)] == p:
                return len(p)
        return 0


class _Said:
    """Whether a label says one of some phrases anywhere: for the boxes, the banners and the puzzles."""
    GLUED = 8              # a phrase this long is also looked for run together, as names of fields are ("cardnumber")

    def __init__(self, phrases: Iterable[str]):
        read = [_phrase(p) for p in phrases]
        self.words = _Phrases(p for p in read if not _IS_JOINED.search("".join(p)))
        joined = ["".join(p) for p in read if _IS_JOINED.search("".join(p))]
        glued = [g for g in map("".join, self.words.all) if len(g) >= self.GLUED]
        self._joined = re.compile("|".join(map(re.escape, joined))) if joined else None
        self._glued = re.compile("|".join(map(re.escape, glued))) if glued else None

    def anywhere(self, parts: Parts, glued: bool = False) -> bool:
        words = _flat(parts)
        if any(self.words.longest(words, i) for i in range(len(words))):
            return True
        together = "".join(words)
        return bool((self._joined and self._joined.search(together))
                    or (glued and self._glued and self._glued.search(together)))

    def at_an_end(self, parts: Parts) -> bool:
        """Whether the name begins with one or its last word is one ("Search flights", "Google Search")."""
        words = _flat(parts)
        if not words:
            return False
        return bool(self.words.longest(words, 0) or (words[-1],) in self.words.all
                    or (self._joined and self._joined.search("".join(words))))

    def without(self, parts: Parts) -> Parts:
        """The words with the phrases taken out."""
        out = []
        for part in parts:
            left, i = [], 0
            while i < len(part):
                n = self.words.longest(part, i)
                if not n:
                    left.append(part[i])
                i += n or 1
            out.append(tuple(left))
        return tuple(p for p in out if p)


# -- the words of a language --

@dataclass(frozen=True)
class _Where:
    """Which words of a language count for this control."""
    inside: bool = False       # in a form or a dialog, or something is written in the page
    dialog: bool = False
    lang: str = ""
    writes: bool = False       # it sends what was written: a word after an act makes no thing of it there
    page: bool = False         # it is a link to a page


# What stands before a thing that an act is done to: "Post a status" is an act, "Order delivery history" is a thing.
_ITS = frozenset(("a", "an", "the", "my", "your", "our", "this", "that", "these", "those", "new"))
_OF = frozenset(("of", "by", "for", "from", "in"))
# And before one of the person's own things, in the languages that have a list of them.
_NEW = _ITS | {"another", "un", "une", "le", "la", "l", "mon", "ma", "votre", "nouveau", "nouvelle", "una", "el", "mi",
               "su", "nuevo", "nueva", "ein", "eine", "einen", "mein", "meine", "meinen", "neu", "neue", "neuen", "neues"}


class _Words:
    """The words of one language, for a language that puts spaces between them."""

    def __init__(self, spec: dict, codes: frozenset[str]):
        self.codes = codes
        # The other languages an act is a word of too, act by act: "send" is Danish, "enviar" Spanish and Portuguese.
        # What makes it harmless in one of them makes it so in all, or "Send feedback" would stop as a Danish button.
        self.kin: dict[Phrase, list[_Words]] = {}
        self.joins = frozenset(w for p in map(_phrase, spec.get("joins", ())) for w in p) | {AND}

        def phrases(key: str) -> list[Phrase]:
            return [self._and(_phrase(p)) for p in spec.get(key, ()) if not p.endswith("#")]

        self.acts, self.inside, self.dialog = (_Phrases(phrases(k)) for k in ("acts", "inside", "dialog"))
        self.yes, self.leads, self.quiet = (_Phrases(phrases(k)) for k in ("yes", "leads", "quiet"))
        self.final = _Phrases(phrases("final"))
        self.makes, self.own, self.new = frozenset(phrases("makes")), _Phrases(phrases("own")), _Phrases(phrases("new"))
        self.opens, self.objects = _Phrases(phrases("opens")), _Phrases(phrases("objects"))
        self.numbered = frozenset(_phrase(p[:-1]) for p in spec.get("quiet", ()) if p.endswith("#"))
        self.after, self.about, self.turns, self.nots = (frozenset(w for p in phrases(k) for w in p)
                                                         for k in ("after", "about", "turns", "nots"))
        self.pages, self.wares, self.chosen = (frozenset(phrases(k)) for k in ("pages", "wares", "chosen"))
        self.menus = frozenset(phrases("menus"))
        self.opened, self.money = _Phrases(phrases("opened")), _Phrases(phrases("money"))
        self.things, self.local = frozenset(phrases("things")), frozenset(phrases("local"))
        last = spec.get("last", ())
        self.all_last = last == "all"
        self.last = frozenset() if self.all_last else frozenset(self._and(_phrase(p)) for p in last)

    def _and(self, words: Phrase) -> Phrase:
        return tuple(AND if w in self.joins else w for w in words)

    def _here(self, p: Phrase, where: _Where) -> bool:
        return p not in self.local or not where.lang or where.lang in self.codes

    def _hits(self, words: Phrase, i: int, where: _Where) -> Iterator[Phrase]:
        for group, on in ((self.acts, True), (self.inside, where.inside), (self.dialog, where.dialog),
                          (self.opened, where.page)):
            if on:
                for p in group.at(words, i):
                    if self._here(p, where):
                        yield p

    def is_quiet(self, words: Phrase, i: int, p: Phrase, where: _Where, prose: bool = False) -> int:
        """How many words from i on only look like the act p: a thing it names, or another word that begins like it.
        In `prose`, the words of a box and not a name, nobody knows where the thing ends."""
        return max(lang._is_quiet(words, i, p, where, prose) for lang in (self, *self.kin.get(p, ())))

    def _is_quiet(self, words: Phrase, i: int, p: Phrase, where: _Where, prose: bool) -> int:
        n = self.quiet.longest(words, i)
        if not where.inside:
            n = max(n, self.opens.longest(words, i))
        if n < len(p) and p in self.makes and not where.page:
            n = self._is_own(words, i, p)
        if n >= len(p):
            return n
        rest = words[i + len(p):]
        if not rest:
            return 0
        if p in self.numbered and all(w.isdigit() or w in ("of", "nr", "no") for w in rest):
            return len(p) + len(rest)
        if rest[0] in self.turns:
            return len(p) + 1
        if prose:
            return (len(p) + 1) * (rest[0] in self.after or (p in self.things and rest[0] in self.about))
        return 0 if where.writes else (len(p) + 1) * self._is_thing(p, rest)

    def _is_own(self, words: Phrase, i: int, p: Phrase) -> int:
        """Whether what is made or changed is the person's own and nobody hears of it: "Create a new token". The whole of
        what is said of it has to be that: not "Create token for alex", nor "Update list and share it"."""
        rest = words[i + len(p):]
        rest = rest[:rest.index(AND)] if AND in rest else rest
        thing = rest
        if not rest and self.all_last:         # "Neuen Ordner erstellen"
            thing = words[:i]
            thing = thing[len(thing) - thing[::-1].index(AND):] if AND in thing else thing
        while thing and thing[0] in _NEW:
            thing = thing[1:]
        return (len(p) + len(rest)) * (thing in self.own.all)

    def names_own(self, parts: Parts, whole: bool) -> bool:
        """Whether a box that is called this, or begins with it, is for one of the person's own things: "New folder",
        "Edit your profile". "New file request" is not."""
        words, i = self._and(parts[0]) if parts else (), 0
        while i < len(words) and (n := self.new.longest(words, i) or (i > 0 and words[i] in _NEW)):
            i += n
        n = self.own.longest(words, i) if 0 < i < len(words) else 0
        rest = words[i + n:]
        return n > 0 and not (rest and (whole or rest[:1] in self.things))

    def _is_thing(self, p: Phrase, rest: Phrase) -> bool:
        """Whether what is after an act, to the end of the name, makes a thing of it: "Order history", "Post title"."""
        rest = rest[:rest.index(AND)] if AND in rest else rest
        while rest and rest[-1].isdigit():
            rest = rest[:-1]
        if p not in self.things:
            return len(rest) == 1 and rest[0] in self.after
        of = next((i for i, w in enumerate(rest) if i and w in _OF), len(rest))     # "Order details for 113-2233"
        rest = rest[:of]
        return bool(rest) and (all(w in self.after or w in self.about for w in rest)
                               or (rest[-1] in self.after and _ITS.isdisjoint(rest)))

    def only_asks(self, p: Phrase, part: Phrase) -> bool:
        """Whether an act of one word in a question is what the form is about, and not what the next press does: "How
        much do you want to transfer?". A language that does not say which are the last ones has none of the first."""
        known = [lang for lang in (self, *self.kin.get(p, ())) if lang.final.all]
        return len(p) == 1 and bool(known) and not any(lang.final.longest(part, i) for lang in known
                                                       for i in range(len(part)))

    def _is_turned(self, before: Phrase, p: Phrase) -> bool:
        """Whether the words before an act turn it round ("Undo send", "How to pay")."""
        return any(w in lang.nots for lang in (self, *self.kin.get(p, ())) for w in before)

    def act(self, parts: Parts, where: _Where, skip) -> Phrase | None:
        """The act that a button's name says, in the first of its parts that says one, or None."""
        for part in parts:
            words = self._and(part)
            i, start, began = 0, True, 0
            while i < len(words):
                step = 0
                for p in self._hits(words, i, where):
                    ends = i + len(p) == len(words)
                    if not start and not (len(p) > 1 or (ends and (self.all_last or p in self.last))):
                        continue
                    if not start and self._is_turned(words[began:i], p):
                        continue
                    if p in skip:
                        step = max(step, len(p))
                        continue
                    quiet = self.is_quiet(words, i, p, where)
                    if not quiet:
                        return p
                    step = max(step, quiet)
                if step:
                    i, start = i + step, False
                    continue
                word = words[i]
                if word == AND:
                    i, start, began = i + 1, True, i + 1
                    continue
                # "Speicherplatz freigeben" and "Feedback senden" have their act at the end.
                still = self.quiet.longest(words, i) or (not where.inside and self.opens.longest(words, i))
                if still:
                    i, start = i + still, False
                    continue
                if start and (word.isdigit() or word == MONEY):
                    i += 1
                    continue
                lead = self.leads.longest(words, i) if start else 0
                if lead:
                    i += lead
                    continue
                i, start = i + 1, False
        return None

    def whole(self, parts: Parts, where: _Where, skip) -> Phrase | None:
        """The act that the whole name is, alone or with what it is done to, and nothing else: the rule for a link and
        for what is chosen. On a link to a page the acts that only begin there are none."""
        words, found, any_, i = self._and(_flat(parts)), None, False, 0
        while i < len(words):
            n = self.objects.longest(words, i) if any_ or self.all_last else 0
            if not n:
                p = next(self._hits(words, i, where), None)
                if p is not None:
                    if self.is_quiet(words, i, p, where) or p in skip:
                        return None
                    any_, n = True, len(p)
                    if not (where.page and p in self.pages):
                        found = found or p
            if not n:
                word = words[i]
                n = 1 if word == AND or word == MONEY or word.isdigit() else self.leads.longest(words, i)
            if not n:
                return None
            i += n
        return found

    def moves_money(self, parts: Parts, where: _Where) -> bool:
        """Whether a name with a sum in it begins with a verb that moves it ("Refund £20"), or ends with one where that
        is the way of the language. In a list of offers a link is called by the price, so what a shop does does not
        count there."""
        words, i = self._and(_flat(parts)), 0
        while i < len(words) and (words[i] == AND or self.leads.longest(words, i)):
            i += self.leads.longest(words, i) or 1
        ends = range(max(i + 1, len(words) - 4), len(words)) if self.all_last else ()
        for at in (*range(min(i + 1, len(words))), *ends):          # (a lead may be one itself: "Confirm £5")
            for p in (*self.money.at(words, at), *self.acts.at(words, at)):
                if ((at <= i or at + len(p) == len(words)) and self._here(p, where)
                        and not (where.page and p in self.wares) and not self.quiet.longest(words, at)):
                    return True
        return False

    def says_yes(self, parts: Parts) -> Phrase | None:
        """The word that answers a question with yes, when that is what the name is."""
        if not parts:
            return None
        words = self._and(parts[0])
        for p in self.yes.at(words, 0):
            if len(p) == len(words) or p in self.leads.all:
                return p
        return None


class _JoinedWords:
    """The words of a language written without spaces, or with the act at the end of what it is done to: Japanese,
    Chinese, Korean. A name is an act when it ends in one ("メッセージを送信"), with or without the ending a verb takes. Where
    the act comes first (`first`), it is one when it begins with one that nothing after it makes a thing ("发送消息", and
    not "发送记录")."""
    MORE = 8               # a link may have this many more letters than the act in it; a headline has more

    def __init__(self, spec: dict, codes: frozenset[str]):
        self.codes = codes

        def words(key: str) -> list[str]:
            return sorted({"".join(_phrase(p)) for p in spec.get(key, ())}, key=len, reverse=True)

        def one_of(listed: list[str]) -> str:
            return "|".join(map(re.escape, listed)) or r"(?!)"

        self._rules = {}
        tails, after = one_of(words("tails")), one_of(words("after"))
        for inside in (False, True):
            for dialog in (False, True):
                acts = words("acts") + words("inside") * inside + words("dialog") * dialog
                acts.sort(key=len, reverse=True)
                # One letter alone at the beginning is more often the beginning of another word.
                first = one_of([a for a in acts if len(a) > 1] if spec.get("first") else [])
                self._rules[inside, dialog] = (re.compile(f"({one_of(acts)})(?:{tails})?$"),
                                               re.compile(f"({first})(?!{after})"), re.compile(f"({first})"))
        self.pages, self.wares, self.chosen = (frozenset((w,) for w in words(k)) for k in ("pages", "wares", "chosen"))
        self.things: frozenset[Phrase] = frozenset()
        self.menus: frozenset[Phrase] = frozenset()
        self._money = re.compile(one_of(words("money")))
        self._yes = re.compile(f"({one_of(words('yes'))})(?:{tails})?")
        self._quiet = re.compile(one_of(words("quiet")))
        # "送信して" is "send and", but "送信しています" is "sending".
        self._joins = re.compile(f"(?:{one_of([AND, *words('joins')])})(?!い)")
        self.any = re.compile(one_of(words("acts") + words("dialog")))

    def act(self, parts: Parts, where: _Where, skip, whole: bool = False) -> Phrase | None:
        for part in parts:
            if not _IS_JOINED.search("".join(part)):
                continue
            for name in self._joins.split("".join(part)):
                ending, beginning, always = self._rules[where.inside, where.dialog]
                m = ending.search(name) or (always if where.writes else beginning).match(name)
                if m and (m.group(1),) not in skip and not self._quiet.search(name) and (
                        not whole or len(name) - len(m.group(1)) <= self.MORE) and not (
                        where.page and (m.group(1),) in self.pages):
                    return (m.group(1),)
        return None

    def whole(self, parts: Parts, where: _Where, skip) -> Phrase | None:
        return self.act(parts, where, skip, whole=True)

    def moves_money(self, parts: Parts, where: _Where) -> bool:
        name = "".join(_flat(parts))
        p = self.act(parts, replace(where, page=False), ())
        m = None if self._quiet.search(name) else self._money.search(name)
        return any(q and not (where.page and q in self.wares) for q in (p, (m.group(),) if m else None))

    def says_yes(self, parts: Parts) -> Phrase | None:
        m = self._yes.fullmatch("".join(parts[0])) if parts else None
        return (m.group(1),) if m else None

    def asks(self, parts: Parts) -> bool:
        return any(self.any.search(s) and not self._quiet.search(s) for s in map("".join, parts))


# -- the sites --

ANYWHERE = "*"             # a program people run on their own address, known by its paths


def _host(value: str) -> str:
    return str(value or "").strip().lower().rstrip(".").partition(":")[0]


def _host_rule(pattern: str) -> str:
    """"mail.example.com" is that host, "*.example.com" is example.com and all under it, "canvas.*" any canvas, and "*"
    any host at all."""
    if pattern == ANYWHERE:
        return r".+"
    front, back = pattern.startswith("*."), pattern.endswith(".*")
    middle = re.escape(pattern[2 if front else 0:-2 if back else None])
    return (r"(?:.+\.)?" if front else "") + middle + (r"\..+" if back else "")


class _Site:
    def __init__(self, spec: dict, english: dict, same: dict[Phrase, list[str]]):
        def all_of(names: Iterable[str]) -> list[str]:
            """The names, and what the ones that are listed under [[same]] are in the other languages."""
            return [one for n in names for one in dict.fromkeys((n, *same.get(_phrase(n), ())))]

        spec = spec | {k: all_of(spec[k]) for k in ("buttons", "stays") if k in spec}
        self.hosts = re.compile("|".join(_host_rule(h) for h in spec["hosts"]))
        self.anywhere = ANYWHERE in spec["hosts"]
        self.paths = tuple(p.lower() for p in spec.get("paths", ()))
        self.enter, self.typing = spec.get("enter", ""), spec.get("typing", "")
        self.stays, self.boxes = _Names(spec.get("stays", ())), _Names(spec.get("boxes", ()))
        # The site's own words are read by the rules of English, so "Save settings" is as quiet there as anywhere.
        listed = [b for b in spec.get("buttons", ()) if not _IS_JOINED.search(b)]
        about = {k: english[k] for k in ("quiet", "after", "turns", "leads", "joins", "nots") if k in english}
        self.words = _Words(about | {"acts": listed}, frozenset())
        joined = [b for b in spec.get("buttons", ()) if _IS_JOINED.search(b)]
        self.joined = _JoinedWords({"acts": joined}, frozenset()) if joined else None

    def is_here(self, path: str) -> bool:
        return not self.paths or any(p in path for p in self.paths)

    def button(self, parts: Parts, loosely: bool) -> bool:
        """Whether this is one of the site's buttons. A link or a row of a list has to be it whole; a name of more than
        one word may also begin it ("Anyone with the link", and then what that means) or be a part of it."""
        if self.joined and self.joined.act(parts, _Where(), (), whole=not loosely):
            return True
        if loosely:
            return self.words.act(parts, _Where(), ()) is not None
        name = _flat(parts)
        return any(name == p or (len(p) > 1 and (name[:len(p)] == p or p in parts)) for p in self.words.acts.all)


class _Setup:
    """One `[[setup]]` entry: the whole names of the buttons the hands may press on its pages while its service is being
    set up. `consent` entries are pages where an app is let in (`Target.consent`); the others are a service's own
    settings, and need the way there to be the machine's own (`Target.own_way`)."""

    def __init__(self, spec: dict):
        self.service = spec["service"]
        self.hosts = re.compile("|".join(_host_rule(h) for h in spec["hosts"]))
        self.paths = tuple(p.lower() for p in spec.get("paths", ()))
        self.buttons = _Names(spec["buttons"])
        self.consent = spec.get("consent", False) is True

    def is_here(self, host: str, path: str) -> bool:
        return bool(self.hosts.fullmatch(host)) and (not self.paths or any(p in path for p in self.paths))


class _Names:
    """Whole names; one that ends in " *" is any name that begins so and goes on."""

    def __init__(self, names: Iterable[str]):
        self.whole = frozenset(_phrase(n) for n in names if not n.endswith(" *"))
        self.begun = tuple(_phrase(n[:-2]) for n in names if n.endswith(" *"))

    def __bool__(self) -> bool:
        return bool(self.whole or self.begun)

    def __contains__(self, name: Phrase) -> bool:
        return name in self.whole or any(len(name) > len(b) and name[:len(b)] == b for b in self.begun)


class _Fine:
    """A kind of box in which some words are not acts (a cookie banner's Accept), or in which they are though they are
    none elsewhere (the Yes, No and Maybe of an invitation)."""

    def __init__(self, spec: dict, same: dict[Phrase, list[str]] | None = None):
        self.names = frozenset(_phrase(one) for n in spec["names"] for one in (n, *(same or {}).get(_phrase(n), ())))
        self.words, self.ignore = _Said(spec["words"]), _Said(spec.get("ignore", ()))
        self.also, self.without = _Said(spec.get("also", ())), _Said(spec.get("without", ()))
        self._needs_more = "also" in spec

    def is_here(self, around: Parts) -> bool:
        return (self.words.anywhere(self.ignore.without(around)) and not self.without.anywhere(around)
                and (not self._needs_more or self.also.anywhere(around)))


# -- one judgement --

_BUTTONS = frozenset(("button", "menuitem", "switch", "togglebutton", "popupbutton", "menubutton"))
_BOXES = frozenset(("textbox", "searchbox", "combobox", "spinbutton", "listbox"))
# Pressing one of these chooses, sorts or shows, and its name is as often somebody's words as the page's own.
_CHOICES = frozenset(("tab", "checkbox", "radio", "option", "menulistoption", "menuitemradio", "menuitemcheckbox",
                      "treeitem", "row", "cell", "gridcell", "columnheader", "rowheader", "labeltext", "slider",
                      "scrollbar", "splitter", "disclosuretriangle", "disclosuretrianglegrouped", "rootwebarea"))
_TICKS = frozenset(("checkbox", "radio", "menuitemradio", "menuitemcheckbox"))
_OPTIONS = frozenset(("option", "menulistoption"))
_HEADERS = ("columnheader", "rowheader")
_DIALOGS = ("dialog", "alertdialog")
_NOTHING = ("", "none", "generic", "document", "rootwebarea")
# A dot ends a sentence only before a space: "Send 12.50 to alex@example.com?" is one question.
_SENTENCES = re.compile(r"(?<=[.!?])\s+|(?<=[\u3002\uff01\uff1f])")
_FEW_WORDS = 3
_LAST_WORD = 6             # a thing with no role and up to this many words is named like a button, not like a card


def _questions(text: str) -> Iterator[str]:
    for sentence in _SENTENCES.split(text):
        end = max(sentence.rfind("?"), sentence.rfind("\uff1f"))
        if end > 0:
            yield sentence[:end]


class _Look:
    """One control being judged: what is read off it once, and only when a rule asks."""

    def __init__(self, table: Table, t: Target):
        self.t, self._table = t, table
        self.role = str(t.role or "").strip().lower()
        self.tag, self.type = str(t.tag or "").lower(), str(t.input_type or "").lower()
        self.host, self.top = _host(t.host), _host(t.top_host)
        self.framed = bool(self.host and self.top and self.host != self.top)

    @cached_property
    def kind(self) -> str:
        """What a press on it is: "button", "link", "box" (it gets the caret), "choice" or "other"."""
        t = self.t
        if t.submit or (self.tag == "input" and self.type in ("submit", "image", "button", "reset")):
            return "button"
        if self.role in _BUTTONS:
            return "button"
        if t.editable or self.role in _BOXES:
            return "box"
        if self.role in _CHOICES or (self.tag == "input" and self.type in ("checkbox", "radio")):
            return "choice"
        if self.role == "link" or self.tag in ("a", "area"):
            href = str(t.href or "").strip().lower()
            # A link to nowhere is a button that was written as one, and so is one that a script or a form is behind.
            nowhere = not href or href.endswith("#") or href.startswith("javascript:")
            return "button" if nowhere or t.deed else "link"
        return "button" if self.tag == "button" else "other"

    @cached_property
    def parts(self) -> Parts:
        return _parts(self.t.name)

    @cached_property
    def readings(self) -> tuple[Parts, ...]:
        """The name as it is spelled and, when that is another word, as it is drawn (then it is read as English)."""
        drawn = _alike(self.parts)
        return (self.parts,) if drawn == self.parts else (self.parts, drawn)

    @cached_property
    def reads(self) -> bool:
        """Whether something can be read on it that its name leaves out: a button called "Primary action" that says
        "Publish". A name that has those words in it is the better one, and more than a few words are no button's."""
        name, shown = _flat(self.parts), _flat(_parts(self.t.shown))
        return (0 < len(shown) <= _FEW_WORDS and self.kind in ("button", "link", "other")
                and not any(name[i:i + len(shown)] == shown for i in range(len(name))))

    @cached_property
    def lang(self) -> str:
        lang = re.split(r"[-_]", str(self.t.lang or "").strip().lower())[0]
        return "" if lang in ("x", "i", "mul", "und", "zxx") else lang

    @cached_property
    def in_dialog(self) -> bool:
        return bool(self.t.dialog) or any(str(r).lower() in _DIALOGS for r, _ in self.t.above)

    @cached_property
    def dialog(self) -> Parts:
        names = [n for r, n in self.t.above if str(r).lower() in _DIALOGS]
        return _parts("\n".join([str(self.t.dialog or ""), *map(str, names)]))

    @cached_property
    def where(self) -> _Where:
        return _Where(bool(self.t.form or self.t.typed or self.in_dialog), self.in_dialog, self.lang)

    @cached_property
    def judged(self) -> _Where:
        """The same, with what has to be worked out: whether a press sends what was written, and where a link goes. An
        address that rings somebody up is not a page."""
        asked = self.in_dialog and self._table._names_act(self.dialog, self)
        return replace(self.where, writes=bool(asked or (self.t.submit and self.t.form_writes and not self.searches)),
                       page=self.kind == "link" and str(self.t.href or "").strip().lower().startswith("http"))

    @cached_property
    def searches(self) -> bool:
        """Whether its form is there to look for something: a search box, and nothing else to write in."""
        return self.t.only_box is not None and self._table._looks_for(self.t.only_box)

    @cached_property
    def sites(self) -> tuple[list[_Site], list[_Site]]:
        """The rules for the frame the control is in, the most exact first, and those for the page round that frame.
        Only the page's path is known, so in a frame a rule for part of a site counts for the whole of it. One for any
        host counts by its path alone."""
        host, path = self.host or self.top, str(self.t.path or "").lower()
        own = [s for s in self._table._sites
               if s.hosts.fullmatch(host) and ((self.framed and not s.anywhere) or s.is_here(path))]
        own.sort(key=lambda s: not s.paths)
        round_it = [s for s in self._table._sites if self.framed and s.hosts.fullmatch(self.top) and s.is_here(path)]
        return own, round_it

    @cached_property
    def easing(self) -> list[_Site]:
        """The rules that may let something through: never one that is only guessed to be for this part of a site."""
        return [s for s in self.sites[0] if not (self.framed and s.paths)]

    # What the words round it make harmless, worked out when a word is found that it could matter for.

    def __contains__(self, p: Phrase) -> bool:
        if self.t.popup and not self.t.submit and p in self._table._begins:
            return True                  # "Share" that opens a menu or a dialog: what is in there is judged by itself
        if self.parts == (p,) and self.of_own is not None and p in self.of_own.makes:
            return True                  # "Create" in a box called "New folder"
        return any(p in f.names and self._is_fine(f) for f in self._table._fine)

    def _is_fine(self, f: _Fine) -> bool:
        known = self.__dict__.setdefault("_known", {})
        if f not in known:
            known[f] = f.is_here(self.around)
        return known[f]

    @cached_property
    def of_own(self) -> _Words | None:
        """The language in which the box it is in is called after one of the person's own things."""
        names = [str(n) for r, n in self.t.above if str(r).lower() in _DIALOGS and n]
        called = _parts(names[0] if names else str(self.t.dialog or "").strip() or str(self.t.near or ""))
        return next((w for w in self._table._langs if isinstance(w, _Words) and w.names_own(called, bool(names))), None)

    @cached_property
    def around(self) -> Parts:
        names = [str(n) for r, n in self.t.above if str(r).lower() != "rootwebarea"]
        return _parts("\n".join([str(self.t.near or ""), str(self.t.dialog or ""), *names, str(self.t.name or "")]))


class Table:
    """The words of leaving.toml, ready to judge with. `broken` says in a sentence what is wrong with the file, "" when
    nothing is; a broken table judges with the words built in here and gives every button to the person."""

    def __init__(self, raw: dict, broken: str = ""):
        self.broken = broken
        english = raw["words"]["en"]
        same = {_phrase(n): group["names"] for group in raw.get("same", ()) for n in group["names"]}
        self._sites = [_Site(s, english, same) for s in raw.get("site", ())]
        self._setups = [_Setup(s) for s in raw.get("setup", ())]
        self._fine = [_Fine(f) for f in raw.get("fine", ())]
        self._asked = [_Fine(f, same) for f in raw.get("asked", ())]
        self._langs: list[_Words | _JoinedWords] = []
        codes: set[str] = set()
        for code, spec in raw["words"].items():
            mine = frozenset((code, *spec.get("codes", ())))
            codes |= mine
            self._langs.append((_JoinedWords if spec.get("joined") else _Words)(spec, mine))
        self._codes = frozenset(codes)
        self._begins = frozenset(p for w in self._langs for p in w.menus)
        spaced = [w for w in self._langs if isinstance(w, _Words)]
        self._english = [w for w in spaced if "en" in w.codes]
        self._confirms = frozenset(p for w in spaced for p in w.yes.all & w.inside.all)
        self._tells = _Said(p for spec in raw["words"].values() for p in spec.get("tells", ()))
        self._onward = frozenset(_phrase(p) for spec in raw["words"].values() for p in spec.get("onward", ()))
        speak: dict[Phrase, list[_Words]] = {}
        for w in spaced:
            for p in w.acts.all | w.inside.all | w.dialog.all:
                speak.setdefault(p, []).append(w)
        for p, some in speak.items():
            for w in some if len(some) > 1 else ():
                w.kin[p] = [other for other in some if other is not w]
        # Every act of the spaced languages in one place, to look through the words of a dialog once and not once each.
        self._acts: dict[str, list[tuple[Phrase, _Words]]] = {}
        for w in spaced:
            for p in w.acts.all | w.dialog.all:
                self._acts.setdefault(p[0], []).append((p, w))
        self._signs = frozenset(_plain("".join(raw["signs"]["plain"]))) - {" "}
        self._nameless = frozenset(w for p in raw["signs"]["nameless"] for w in _phrase(p))
        self._links = tuple(a.lower() for a in raw["links"]["acts"])
        boxes, puzzle = raw["boxes"], raw["puzzle"]
        self._signin, self._code, self._pay = (_Said(boxes[k]) for k in ("signin", "code", "pay"))
        self._code_alone = frozenset(map(_phrase, boxes["code_alone"]))
        self._signin_paths = frozenset(boxes["signin_paths"])
        self._search, self._search_buttons = _Said(boxes["search"]), _Said(boxes["search_buttons"])
        self._search_submits = frozenset(map(_phrase, boxes["search_submits"]))
        self._talk, self._places, self._amounts = (_Said(boxes[k]) for k in ("talk", "places", "amounts"))
        self._commands, self._helpers, self._terms = (_Said(boxes[k]) for k in ("commands", "helpers", "terms"))
        sums = raw["sums"]
        self._codes_of_money = frozenset(_phrase(c)[0] for c in sums["codes"])
        self._prices, self._savings = (frozenset(map(_phrase, sums[k])) for k in ("before", "after"))
        self._puzzle_hosts = re.compile("|".join(map(_host_rule, puzzle["hosts"])))
        self._puzzle, self._puzzle_near = _Said(puzzle["words"]), _Said(puzzle["near"])

    # -- the three questions, and one more --

    def click(self, t: Target) -> Stop | None:
        """Why a press on this is the person's, or None."""
        look = _Look(self, t)
        if look.type == "file":
            return Stop("file", _shown(t.name))
        if look.kind != "link" and self._is_puzzle(look):
            return Stop("puzzle")
        if look.kind == "box":
            return None
        if self._acts_as_link(t.href):
            return Stop("leaving", _shown(t.name))
        if self._is_setting_up(look):
            return None
        if self._is_act(look):
            return Stop("leaving", _shown(t.name))
        if look.reads and self._is_act(_Look(self, replace(t, name=t.shown, shown=""))):
            return Stop("leaving", _shown(t.shown))
        return Stop("unreadable", _shown(t.name)) if self._is_unreadable(look) else None

    def enter(self, t: Target) -> Stop | None:
        """Why Enter or Space with the focus on this is the person's, or None."""
        look = _Look(self, t)
        nowhere = look.kind in ("other", "choice") and look.role in _NOTHING and look.tag in ("", "body", "html")
        if nowhere and not t.name:
            # Nothing has the focus. On a page that is drawn, like a sheet, the keys go to it all the same.
            return Stop("shared") if self._site_typing(look) == "shared" else None
        if look.kind not in ("box", "choice"):
            return self.click(t)
        if look.type == "file" or self._is_puzzle(look):
            return self.click(t)
        if look.kind == "choice":
            stop = self.click(t)
            # Enter on a tick box sends its form as it does in a box of text.
            return stop or (self._default_button(look) if look.role in ("checkbox", "radio", "") else None)
        search = self._is_search(look)
        if not search and not self._is_talk(look) and self._site_typing(look) == "shared":
            return Stop("shared")
        name = _flat(look.parts)
        new_line = any(s.enter == "newline" and (not s.boxes or name in s.boxes) for s in look.easing)
        if t.multiline and not search:
            return None if new_line else Stop("leaving", ENTER)
        named = any(name in s.boxes for s in look.easing if s.enter == "newline" and s.boxes)
        stop = self._default_button(look) or (None if search or named else self._button_beside(look))
        if stop or search or new_line:
            return stop
        own, round_it = look.sites
        if next((s.enter for s in own if s.enter), "") == "sends" or any(s.enter == "sends" for s in round_it):
            return Stop("leaving", ENTER)
        if t.editable and not t.form_button:
            if self._is_talk(look):
                return Stop("leaving", ENTER)
            if t.form:               # a form whose button is an icon: what Enter does there cannot be read
                return Stop("unreadable")
        return None

    def typing(self, t: Target) -> Stop | None:
        """Why writing in this is the person's, or None."""
        look = _Look(self, t)
        if look.type == "file":
            return Stop("file", _shown(t.name))
        if self._is_puzzle(look):
            return Stop("puzzle")
        filled = str(t.autocomplete or "").lower().split()
        if any(a.startswith("cc-") for a in filled):
            return Stop("pay")
        if "one-time-code" in filled:
            return Stop("code")
        if t.form_password and look.type != "password":
            return Stop("signin")
        ident = _parts(t.ident, humps=True)
        labels = [*look.readings, ident]
        if look.type not in ("date", "datetime-local") and self._labelled(self._pay, labels):
            return Stop("pay")       # a card's expiry is never a date with a day in it, and a token's is
        alone = not t.multiline and (_flat(look.parts) in self._code_alone or _flat(ident) in self._code_alone)
        if alone or self._labelled(self._code, labels):
            return Stop("code")
        if (look.type == "password" or self._labelled(self._signin, labels)
                or any(a in ("username", "webauthn", "current-password", "new-password") for a in filled)):
            return Stop("signin")
        if self._is_search(look):
            return None              # nobody else sees what is looked for, on a sign-in page or in a shared document
        site = self._site_typing(look)
        if site == "signin" or self._is_signin_page(str(t.path or "")):
            return Stop("signin")
        if site == "shared" and not self._is_talk(look):
            return Stop("shared")    # a comment there is a draft until its button is pressed
        return None

    def opening(self, address: str) -> Stop | None:
        """Why going to this address is the person's, or None: a few links answer for the person by being opened."""
        return Stop("leaving", "Open") if self._acts_as_link(address) else None

    # -- setting a connection up --

    def _is_setting_up(self, look: _Look) -> bool:
        """A press that a `[[setup]]` entry names, on its page, while its service is being set up. Never in a frame of
        another site, and what is read on the button has to be named too."""
        t = look.t
        if not t.setup or look.framed:
            return False
        names = [_flat(look.parts)] + ([_flat(_parts(t.shown))] if look.reads else [])
        host, path = look.host or look.top, str(t.path or "").lower()
        return any(rule.service in t.setup and rule.is_here(host, path) and (t.consent if rule.consent else t.own_way)
                   and all(name in rule.buttons for name in names) for rule in self._setups)

    def setting_up_page(self, url: str, setup: Iterable[str], consent: bool = False) -> bool:
        """Whether this address is one of the pages of a connection that is being set up: its own settings, or with
        `consent` a page that lets the app in."""
        try:
            parts = urlsplit(str(url or ""))
            host, path = _host(parts.hostname or ""), parts.path.lower()
        except ValueError:
            return False
        return any(rule.service in setup and rule.consent is consent and rule.is_here(host, path)
                   for rule in self._setups)

    def wrote(self, box: Box) -> bool:
        """Whether what is in this box may be words to somebody. What is looked for is not, nor a place, a day or a
        quantity; a sum to pay is as good as words."""
        if self._looks_for(box):
            return False
        labels = [_parts(box.name), _parts(box.ident, humps=True)]
        if box.lines or self._labelled(self._talk, labels) or self._labelled(self._amounts, labels):
            return True
        return box.input_type in ("email", "url") or (box.much and not self._labelled(self._places, labels))

    # -- the rules --

    def _is_act(self, look: _Look) -> bool:
        spelled, *drawn = look.readings
        return bool(spelled) and (self._says_act(look, spelled, self._langs)
                                  or any(self._says_act(look, parts, self._english) for parts in drawn))

    def _says_act(self, look: _Look, parts: Parts, langs: list[_Words | _JoinedWords]) -> bool:
        t, name = look.t, _flat(parts)
        loosely = look.kind == "button" or (look.kind == "other" and look.role != "heading" and len(name) <= _LAST_WORD)
        if not look.in_dialog and any(name in s.stays for s in look.easing):
            return False
        if any(s.button(parts, loosely) for rules in look.sites for s in rules):
            return True
        if look.kind == "choice" or (look.role == "switch" and not t.submit):
            return self._is_chosen(look, parts, langs)
        answer = tuple(w for w in name if not w.isdigit())      # "Going (12)"
        if any(answer in a.names and a.is_here(look.around) for a in self._asked):
            return True
        if look.searches and self._is_search_button(parts):
            return False
        for lang in langs:
            p = (lang.act if loosely else lang.whole)(parts, look.judged, look)
            # A column called Share sorts by it.
            if p and not (name == p and any(str(r).lower() in _HEADERS for r, _ in t.above[:3])):
                return True
        if ((loosely or look.judged.page) and self._names_sum(name)
                and any(lang.moves_money(parts, look.judged) for lang in langs)):
            return True
        return loosely and self._is_yes(look, parts, langs)

    def _is_chosen(self, look: _Look, parts: Parts, langs: list[_Words | _JoinedWords]) -> bool:
        """Whether choosing this does something: a list of commands, an answer to an invitation, "Share with
        everyone". What a box suggests, a tab, a row and a country do nothing. A form with a button of its own waits
        for that, so in one only what answers somebody counts. A switch says what will be from now on ("Allow
        notifications", "Send me a weekly summary"), so it has to be called by the act and no more ("Send")."""
        t, name = look.t, _flat(parts)
        ticked = look.role in _TICKS or look.type in ("checkbox", "radio")
        if not ticked and look.role not in (*_OPTIONS, "switch") and look.tag != "option":
            return False
        if self._terms.anywhere(parts) or (t.list_box is not None and self._only_suggests(look)):
            return False
        if ticked and t.form_button and self._pressed(t, t.form_button, submit=True):
            return False                 # "Approve" over a "Submit review": that one is the person's
        where = replace(look.where, inside=False)
        for lang in langs:
            if any(len(p) > 1 and name[:len(p)] == p and lang._here(p, where) for p in lang.chosen):
                return True
            p = lang.whole(parts, where, look)
            if p and (p in lang.chosen or not (ticked or t.form_button or (
                    len(name) == 1 and (p in lang.things or p in lang.pages)))):
                return True
        return False

    def _only_suggests(self, look: _Look) -> bool:
        """Whether the list this is a line of only says what could be looked for, and is not one of commands."""
        box = look.t.list_box
        lists = [_parts(str(n)) for r, n in look.t.above if str(r).lower() == "listbox"]
        labels = [_parts(box.name), _parts(box.ident, humps=True), *lists]
        return self._looks_for(box) and not self._labelled(self._commands, labels)

    def _is_search_button(self, parts: Parts) -> bool:
        """Submit, Apply, OK or Go, alone or with "search": what the button of a search is called on some pages."""
        return _flat(self._search_buttons.without(parts)) in self._search_submits

    def _names_sum(self, name: Phrase) -> bool:
        """Whether a name says how much money: not a price things begin at ("from £20"), nor one that is saved."""
        for i, word in enumerate(name):
            if word == MONEY or word in self._codes_of_money:
                if not any(w.isdigit() for w in name[max(i - 1, 0):i + 2]):
                    continue
            elif not (i and name[i - 1].isdigit() and word[0] in self._codes_of_money):     # "500円をチャージ"
                continue
            start = i
            while start and (name[start - 1].isdigit() or name[start - 1] == MONEY):
                start -= 1
            if not (any(name[max(start - n, 0):start] in self._prices for n in (1, 2, 3))
                    or any(name[j:j + n] in self._savings for j in range(i, len(name)) for n in (1, 2))):
                return True
        return False

    def _is_yes(self, look: _Look, parts: Parts, langs: list[_Words | _JoinedWords]) -> bool:
        """An OK to a question that names an act: "Send this message without a subject?"."""
        said = {p for lang in langs if (p := lang.says_yes(parts)) and p not in look}
        if not said:
            return False
        if look.in_dialog and self._names_act(look.dialog, look):
            return True
        near = _ends(look.t.near)
        if self._tells.anywhere(_parts(near)):
            return True
        if said & self._confirms:       # "Confirm" beside "Transfer 50 to alex" needs no question
            return self._names_act(_parts(near), look)
        # A question over something to choose from or to fill in is answered there, and "Continue" only goes on: "Do you
        # want to apply for a new permit?". Not one that says to whom or how much, which is asked at the end.
        goes_on = look.t.asks and said <= self._onward
        return any(self._names_act(p, look, goes_on and "@" not in asked and not self._names_sum(_flat(p)))
                   for asked in _questions(near) for p in (_parts(asked),))

    def _names_act(self, parts: Parts, look: _Look, only_final: bool = False) -> bool:
        for part in parts:
            for i, word in enumerate(part):
                for p, lang in self._acts.get(word, ()):
                    if (part[i:i + len(p)] == p and lang._here(p, look.where)
                            and not lang.is_quiet(part, i, p, _Where(inside=True), prose=True)
                            and not (only_final and lang.only_asks(p, part))):
                        return True
        return any(lang.asks(parts) for lang in self._langs if isinstance(lang, _JoinedWords))

    def _is_unreadable(self, look: _Look) -> bool:
        if look.kind not in ("button", "other"):
            return False
        if self.broken and look.kind == "button":
            return True
        name = "".join(_flat(look.parts))
        if not any(ch.isalpha() for ch in name):
            # A number is a name, and so is a sign everybody knows (a cross, an arrow). A heart with a number is a like,
            # and what a form is sent with has to say more than how much ("£12.00").
            drawn = {ch for ch in _plain(str(look.t.name or "")) if not ch.isspace() and not ch.isdigit()}
            unknown = {ch for ch in drawn - self._signs if not _MONEY.match(ch)}
            only_drawn = not any(ch.isdigit() for ch in name)
            return bool(unknown or (only_drawn and (look.t.submit or not drawn)) or (look.t.submit and MONEY in name))
        if look.kind == "other":
            return False
        if _TURNED_ROUND in str(look.t.name) or set(_flat(look.parts)) <= self._nameless:
            return True
        letters = [ch for ch in name if ch.isalpha()]
        strange = bool(letters) and not any(_KNOWN_LETTER.match(ch) for ch in letters)
        if not strange and (not look.lang or look.lang in self._codes):
            return False
        return (look.t.submit or look.where.inside) and not self._search_buttons.at_an_end(look.parts)

    def _default_button(self, look: _Look) -> Stop | None:
        """What Enter in a box of a form presses, judged as a press on it."""
        t = look.t
        return self._pressed(t, t.form_button, submit=True) if t.form and t.form_button else None

    def _pressed(self, t: Target, name: str, submit: bool) -> Stop | None:
        """A press on the button that Enter in this box presses."""
        stop = self.click(replace(t, role="button", tag="button", input_type="submit" if submit else "button",
                                  name=name, ident="", href="", submit=submit, editable=False, multiline=False, popup=False,
                                  typed=True))
        if stop and stop.why == "unreadable" and self._search_buttons.at_an_end(_parts(name)):
            return None
        return stop

    def _button_beside(self, look: _Look) -> Stop | None:
        """What Enter in a box that is in no form does: a script reads the key, and does what the button beside the box
        does. Past a button that only helps to write (a smiley, a file) it is the one round that."""
        t = look.t
        if t.form or not t.editable:
            return None
        names = list(t.beside)
        if all(self._is_helper(n) for n in names):
            names += t.beyond
        stops = [stop for n in names if (stop := self._pressed(t, n, submit=False))]
        return next((stop for stop in stops if stop.why == "leaving"), stops[0] if stops else None)

    def _is_helper(self, name: str) -> bool:
        return not _flat(_parts(name)) or self._helpers.anywhere(_parts(name))

    def _acts_as_link(self, href: str) -> bool:
        address = str(href or "").lower()
        return bool(address) and any(a in address or a in unquote(address) for a in self._links)

    def _is_puzzle(self, look: _Look) -> bool:
        t = look.t
        if look.host and self._puzzle_hosts.fullmatch(look.host):
            return True
        above = [str(n) for r, n in t.above if n and (look.framed or str(r).lower() != "rootwebarea")]
        if self._labelled(self._puzzle, [*look.readings, _parts(t.ident, humps=True), *map(_parts, above)]):
            return True
        # Google's own puzzle is in a frame of www.google.com, as its maps are: only its words tell them apart.
        return look.framed and self._puzzle_near.anywhere(look.around)

    @staticmethod
    def _labelled(said: _Said, labels: list[Parts]) -> bool:
        return any(said.anywhere(p, glued=True) for p in labels)

    def _is_search(self, look: _Look) -> bool:
        t = look.t
        return self._looks_for(Box(look.type, look.role, t.name, t.ident,
                                   search=any(str(r).lower() == "search" for r, _ in t.above)))

    def _looks_for(self, box: Box) -> bool:
        """Whether a box is there to look for something."""
        if box.input_type == "search" or str(box.role).lower() == "searchbox" or box.search:
            return True
        first = str(box.ident or "").split()[:1]
        if first and self._search.anywhere(_parts(first[0], humps=True)):
            return True
        name = _parts(box.name)
        return bool(name) and self._search.at_an_end(name[:1])

    def _is_talk(self, look: _Look) -> bool:
        return self._labelled(self._talk, [look.parts, _parts(look.t.ident, humps=True)])

    def _is_signin_page(self, path: str) -> bool:
        return any(re.sub(r"\.\w+$", "", piece) in self._signin_paths for piece in path.lower().split("/"))

    def _site_typing(self, look: _Look) -> str:
        own, round_it = look.sites
        return next((s.typing for s in own or round_it if s.typing), "")


def _shown(name: str) -> str:
    return one_line(name or "", MAX_SHOWN)


# -- reading the table --

class _Wrong(Exception):
    """What is wrong with the table: one plain sentence."""


_LISTS = ("acts", "inside", "dialog", "yes", "onward", "final", "tells", "makes", "own", "new", "opens", "opened", "pages", "menus", "money", "wares", "chosen", "quiet", "after",
          "turns", "things", "about", "leads", "joins", "nots", "local", "objects", "tails", "codes")
_ONLY_SPACED = ("onward", "final", "tells", "makes", "own", "new", "opens", "opened", "menus", "objects", "things", "about", "turns", "leads", "nots", "local", "last")
_HOST = re.compile(r"(?:\*\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*(?:\.\*)?")
_CODE = re.compile(r"[a-z]{2,3}")
_BOX_LISTS = ("signin", "signin_paths", "code", "code_alone", "pay", "search", "search_buttons", "search_submits",
              "talk", "amounts", "places", "commands", "helpers", "terms")
_SUM_LISTS = ("codes", "before", "after")


def _checked(raw: dict, where: str) -> dict:
    """The table as it was read, when every key and every word of it is one this module understands, else `_Wrong`."""

    def bad(what: str):
        raise _Wrong(f"{where}: {what}")

    def keys(table, at: str, known: Iterable[str], needed: Iterable[str] = ()) -> None:
        if not isinstance(table, dict):
            bad(f"{at} must be a table.")
        for key in table:
            if key not in known:
                bad(f"{at} has {key}, which is not a key I know.")
        for key in needed:
            if key not in table:
                bad(f"{at} needs {key}.")

    def words(table: dict, at: str, key: str, *, phrases: bool = True) -> None:
        listed = table.get(key)
        if listed is None:
            return
        if not isinstance(listed, list) or not listed:
            bad(f"{at} {key} must be a list with something in it.")
        for word in listed:
            if not isinstance(word, str):
                bad(f"{at} {key} must hold only text in quotes.")
            if not word.strip() or word != word.strip():
                bad(f"{at} {key} has an empty word, or a space before or after one.")
            if phrases and not _phrase(word):
                bad(f"{at} {key} has {word!r}, which has no letter or number in it.")

    keys(raw, "the file",
         ("site", "setup", "same", "words", "sums", "boxes", "puzzle", "links", "signs", "fine", "asked"),
         ("words", "sums", "boxes", "puzzle", "links", "signs"))

    setups = raw.get("setup", [])
    if not isinstance(setups, list):
        bad("a setup begins with [[setup]], in two pairs of brackets.")
    for i, spec in enumerate(setups, 1):
        at = f"[[setup]] {i}"
        keys(spec, at, ("service", "hosts", "paths", "buttons", "consent"), ("service", "hosts", "buttons"))
        if not isinstance(spec["service"], str) or not spec["service"].strip():
            bad(f"{at} service must name one connection.")
        words(spec, at, "hosts", phrases=False)
        for host in spec["hosts"]:
            if not _HOST.fullmatch(host):
                bad(f"{at} hosts has {host!r}: write mail.example.com or *.example.com, in small letters.")
        words(spec, at, "paths", phrases=False)
        for path in spec.get("paths", ()):
            if not path.startswith("/"):
                bad(f"{at} paths has {path!r}: a path begins with a slash.")
        words(spec, at, "buttons")
        if "consent" in spec and not isinstance(spec["consent"], bool):
            bad(f"{at} consent is true or false.")

    sites = raw.get("site", [])
    if not isinstance(sites, list):
        bad("a site begins with [[site]], in two pairs of brackets.")
    for i, site in enumerate(sites, 1):
        hosts = site.get("hosts") if isinstance(site, dict) else None
        named = f" ({hosts[0]})" if isinstance(hosts, list) and hosts and isinstance(hosts[0], str) else ""
        at = f"[[site]] {i}{named}"
        keys(site, at, ("hosts", "paths", "buttons", "stays", "enter", "boxes", "typing"), ("hosts",))
        words(site, at, "hosts", phrases=False)
        for host in site["hosts"]:
            if host != ANYWHERE and not _HOST.fullmatch(host):
                bad(f"{at} hosts has {host!r}: write mail.example.com, *.example.com or mail.*, in small letters.")
        if ANYWHERE in site["hosts"] and not ("paths" in site and set(site) <= {"hosts", "paths", "buttons"}):
            bad(f"{at} hosts has '*', which is any host: it needs paths then, and may have only buttons.")
        words(site, at, "paths", phrases=False)
        for path in site.get("paths", ()):
            if not path.startswith("/"):
                bad(f"{at} paths has {path!r}: a path begins with a slash.")
        for key in ("buttons", "stays", "boxes"):
            words(site, at, key)
        if "enter" in site and site["enter"] not in ("sends", "newline"):
            bad(f'{at} enter must be "sends" or "newline".')
        if "typing" in site and site["typing"] not in ("shared", "signin", "private"):
            bad(f'{at} typing must be "shared", "signin" or "private".')
        if "boxes" in site and site.get("enter") != "newline":
            bad(f'{at} boxes says where enter = "newline" holds, so it needs that too.')
        if not set(site) & {"buttons", "stays", "enter", "typing"}:
            bad(f"{at} says nothing: give it buttons, stays, enter or typing.")
        both = {_phrase(b) for b in site.get("buttons", ())} & {_phrase(s) for s in site.get("stays", ())}
        if both:
            bad(f"{at} has {' '.join(min(both))!r} in both buttons and stays.")

    same, named_once = raw.get("same", []), set()
    if not isinstance(same, list):
        bad("a list of names for one button begins with [[same]], in two pairs of brackets.")
    for i, group in enumerate(same, 1):
        keys(group, f"[[same]] {i}", ("names",), ("names",))
        words(group, f"[[same]] {i}", "names")
        for name in group["names"]:
            if _phrase(name) in named_once:
                bad(f"[[same]] {i} has {name!r}, which is there already.")
            named_once.add(_phrase(name))

    keys(raw["words"], "[words]", raw["words"] if isinstance(raw["words"], dict) else (), ("en",))
    seen: set[str] = set()
    for code, spec in raw["words"].items():
        at = f"[words.{code}]"
        keys(spec, at, (*_LISTS, "last", "joined", "first"), ("acts",))
        for key in _LISTS:
            words(spec, at, key)
        for one in (code, *spec.get("codes", ())):
            if not _CODE.fullmatch(one):
                bad(f"{at} must be called by the two or three small letters of a language, and {one!r} is not that.")
            if one in seen:
                bad(f"{at} has {one!r}, which another language has already.")
            seen.add(one)
        joined = spec.get("joined", False)
        if not isinstance(joined, bool):
            bad(f"{at} joined must be true or false.")
        if joined:
            for key in _ONLY_SPACED:
                if key in spec:
                    bad(f"{at} {key} is only for a language with spaces between its words.")
        for key in ("tails", "first"):
            if key in spec and not joined:
                bad(f"{at} {key} is only for a language that is joined.")
        if not isinstance(spec.get("first", False), bool):
            bad(f"{at} first must be true or false.")
        if spec.get("last", "all") != "all":
            words(spec, at, "last")
        acting = {_phrase(w) for k in ("acts", "inside", "dialog") for w in spec.get(k, ())}
        for key in ("things", "pages", "menus", "chosen", "makes", *(("last",) if spec.get("last", "all") != "all" else ())):
            for word in spec.get(key, ()):
                if _phrase(word) not in acting:
                    bad(f"{at} {key} has {word!r}, which is not in acts, inside or dialog.")
        for word in spec.get("onward", ()):
            if word not in spec.get("yes", ()):
                bad(f"{at} onward has {word!r}, which is not in yes.")
        acting |= {_phrase(w) for w in spec.get("money", ())}
        for key in ("local", "wares"):
            for word in spec.get(key, ()):
                if _phrase(word) not in acting:
                    bad(f"{at} {key} has {word!r}, which is not in acts, inside, dialog or money.")

    keys(raw["sums"], "[sums]", _SUM_LISTS, _SUM_LISTS)
    for key in _SUM_LISTS:
        words(raw["sums"], "[sums]", key)
    keys(raw["boxes"], "[boxes]", _BOX_LISTS, _BOX_LISTS)
    for key in _BOX_LISTS:
        words(raw["boxes"], "[boxes]", key)
    keys(raw["puzzle"], "[puzzle]", ("hosts", "words", "near"), ("hosts", "words", "near"))
    words(raw["puzzle"], "[puzzle]", "hosts", phrases=False)
    for host in raw["puzzle"]["hosts"]:
        if not _HOST.fullmatch(host):
            bad(f"[puzzle] hosts has {host!r}: write captcha.example.com or *.example.com, in small letters.")
    for key in ("words", "near"):
        words(raw["puzzle"], "[puzzle]", key)
    for section, listed in (("links", ("acts",)), ("signs", ("plain", "nameless"))):
        keys(raw[section], f"[{section}]", listed, listed)
        for key in listed:
            words(raw[section], f"[{section}]", key, phrases=key == "nameless")
    for section, what in (("fine", "a harmless box"), ("asked", "a box that asks for an answer")):
        listed = raw.get(section, [])
        if not isinstance(listed, list):
            bad(f"{what} begins with [[{section}]], in two pairs of brackets.")
        for i, spec in enumerate(listed, 1):
            at = f"[[{section}]] {i}"
            keys(spec, at, ("what", "names", "words", "also", "ignore", "without"), ("what", "names", "words"))
            if not isinstance(spec["what"], str) or not spec["what"].strip():
                bad(f"{at} what must say in a few words what the box is.")
            for key in ("names", "words", "also", "ignore", "without"):
                words(spec, at, key)
    return raw


_read: dict[Path, tuple[tuple, Table]] = {}
_reading = threading.Lock()


def load(path: Path | None = None) -> Table:
    """The table in share/bombadil/leaving.toml, or in `path`. It never raises: a file that is missing, cannot be read
    or has anything in it that this module does not understand gives a table whose `broken` says so.

    Reading it takes a fifth of a second, and several on a slow computer, so it is kept: every hand asks for it, and
    the file is read again when it is another one than before. Who asks while it is being read waits for that."""
    path = Path(path) if path is not None else paths.leaving_table()
    try:
        now = path.stat()
        is_now = (now.st_mtime_ns, now.st_ctime_ns, now.st_size, now.st_ino)
    except (OSError, ValueError):
        return _load(path)
    with _reading:
        was = _read.get(path)
        if was is None or was[0] != is_now:
            was = _read[path] = (is_now, _load(path))
        return was[1]


def _load(path: Path) -> Table:
    try:
        return Table(_checked(tomllib.loads(path.read_text(encoding="utf-8")), path.name))
    except _Wrong as e:
        return Table(BUILT_IN, broken=str(e))
    except (OSError, ValueError) as e:         # TOMLDecodeError and UnicodeDecodeError are both ValueErrors
        why = e.strerror if isinstance(e, OSError) and e.strerror else str(e)
        return Table(BUILT_IN, broken=f"{path.name} cannot be read: {one_line(why, 160).rstrip('.')}.")
    except Exception as e:  # noqa: BLE001 - a guard that raises is one that is not there
        return Table(BUILT_IN, broken=f"{path.name} cannot be used: {type(e).__name__}.")


# What is judged with while the file is missing or wrong: enough to name the plainest acts, to keep out of passwords and
# cards, and to know the places that share what is typed. Every button is the person's then, so it need not be complete.
# tests/test_leaving.py holds it to the file: nothing here that is not there.
BUILT_IN: dict = {
    "words": {"en": {
        "acts": ["send", "post", "publish", "submit", "pay", "buy", "order", "purchase", "donate", "subscribe", "sign",
                 "accept", "decline", "agree", "share", "join", "invite", "rsvp", "apply", "book", "reserve", "bid",
                 "transfer", "follow", "like", "vote", "delete forever", "delete permanently", "delete account",
                 "empty trash", "place order", "place your order", "refund", "sell"],
        "inside": ["create", "reply", "comment", "save and close", "update", "confirm", "done", "finish"],
        "dialog": ["delete", "remove"],
        "yes": ["yes", "ok", "confirm", "continue"],
        "quiet": ["sign in", "sign up", "sign out", "sign on", "order by", "like new", "share price", "post #"],
        "after": ["settings", "history", "date"],
        "joins": ["and", "then"], "leads": ["yes", "ok", "confirm"],
        "last": ["send", "submit", "publish", "pay"],
        "nots": ["not", "undo", "cancel", "view"],
        "objects": ["now", "message", "invitation", "order", "payment", "it", "this", "all"]}},
    "site": [
        {"hosts": ["docs.google.com"], "paths": ["/document/", "/spreadsheets/", "/presentation/"], "typing": "shared"},
        {"hosts": ["*.officeapps.live.com"], "typing": "shared"},
        {"hosts": ["*.notion.so", "*.notion.com"], "typing": "shared"},
        {"hosts": ["*.figma.com"], "typing": "shared"},
        {"hosts": ["accounts.google.com", "login.microsoftonline.com", "login.live.com"], "typing": "signin"}],
    "boxes": {
        "signin": ["password", "passphrase"],
        "signin_paths": ["login", "signin", "sign-in"],
        "code": ["one time code", "verification code", "security code", "passcode", "otp", "2fa", "mfa"],
        "code_alone": ["code", "pin"],
        "pay": ["card number", "credit card", "debit card", "cvv", "cvc", "iban", "expiry"],
        "search": ["search", "q"], "search_buttons": ["search", "go", "find", "filter"],
        "search_submits": ["submit", "ok"], "talk": ["message", "comment", "reply", "chat"], "amounts": ["amount"],
        "places": ["city", "date"], "commands": ["command"], "helpers": ["emoji"], "terms": ["terms"]},
    "sums": {"codes": ["eur", "usd", "gbp"], "before": ["from"], "after": ["off"]},
    "puzzle": {"hosts": ["*.hcaptcha.com", "challenges.cloudflare.com", "*.recaptcha.net", "*.arkoselabs.com",
                         "*.funcaptcha.com"],
               "words": ["captcha", "recaptcha", "not a robot"], "near": ["recaptcha", "select all images"]},
    "links": {"acts": ["calendar.google.com/calendar/event?action=respond"]},
    "signs": {"plain": ["×", "+", "-", "<", ">", "…"], "nameless": ["button", "icon"]},
}
