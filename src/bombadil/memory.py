"""What Bombadil knows about the person: one plain file, ~/.bombadil/memory.md.

Both AIs read it at the start of every conversation, because ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md
are links to it. Where the person has a file of their own under one of those names it is left alone, and
agentd puts the facts into that AI's prompt instead. The vendors' own hidden memories are off
(providers.py), so this file is all the agent remembers about them, and they can read and edit it.

A fact is kept when it is the person's own word. Anything else (a page said it, a file said it, a turn
nobody typed wrote it) is held in memory-held.md, which nothing loads, until they press Keep. What each
turn learned and forgot is written down by turn number, so that "undo" can take it back.

Also here: the loose ends ("VPN kill switch not set up yet"), at most seven, which fade after a week.
"""

import hashlib
import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from . import paths, plaintext

MAX_BYTES = 256 * 1024          # what the brain reads of the file (brain/witnesses.MEMORY_MAX)
MAX_FACT = 200
MAX_NOTE = 6000                 # what goes into a prompt when the file is not linked
MAX_HELD = 20
HELD_SECS = 30 * 86400
MAX_OPEN = 7
OPEN_SECS = 7 * 86400
MAX_LOG = 400
MAX_REWRITE = 8 * 1024 * 1024   # a bigger file is left as it is: rewriting a part of it would lose the rest

MARK = "# What Bombadil knows about you"
HEADER = (MARK + "\n# One fact per line. Say \u201cforget …\u201d or edit this file. Claude and Codex read it when they "
          "start.\n")
HELD_HEADER = "# Held until you press Keep. Nothing reads this file.\n"

_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]")
_HELD_LINE = re.compile(r"^- (.*?) <!--(\{.*\})-->\s*$")


def _log(what: str, e: BaseException) -> None:
    print(f"agentd: memory: {what}: {type(e).__name__}: {e}", file=sys.stderr)


# -- words --

def clean(text, limit: int = MAX_FACT) -> str:
    """One fact as the file holds it: a single line, with no control or hidden characters, that the file cannot
    take for a heading, a bullet or a comment."""
    s = plaintext.strip(_CONTROL.sub(" ", str(text if text is not None else "")))
    s = " ".join(s.replace("<!--", "").replace("-->", "").split())
    return s.lstrip("-*# ").strip()[:limit].rstrip()


def fact_of(line: str) -> str | None:
    """The fact a line of memory.md holds, by the brain's rule: headings, blanks and fragments are none."""
    text = line.strip().lstrip("-*").strip()
    return None if len(text) < 3 or text.startswith("#") else text


def _key(fact: str) -> str:
    return " ".join(fact.split()).casefold().rstrip(" .!;,")


def fact_id(fact: str) -> str:
    return "f-" + hashlib.sha1(_key(fact).encode()).hexdigest()[:16]


_PERSON = frozenset({"you", "user", "the user", "me", "person", "the person", "their words", "your words"})


def from_the_person(source) -> bool:
    """Did the agent say this is what the person told it? A claim, checked against what they typed (keeps)."""
    return str(source or "").strip().casefold().rstrip(".") in _PERSON


def label_of(source) -> str:
    """Where a held fact came from, in a few words. A URL gives its host and path, never a query or a login."""
    s = clean(source, 200)
    if "://" in s:
        try:
            u = urlsplit(s)
            s = (u.hostname or "") + u.path.rstrip("/")
        except ValueError:
            s = ""
    return "" if from_the_person(s) else s[:60]


_WORDS = re.compile(r"[^\W\d_]+|\d+")
_STOP = frozenset("""a an the to of in on at for from with by and or but as is are be am was were been being it its
that this these those they them their theirs he she his her hers him i me my mine we our us you your user users
person has have had do does did so also very really just when where how who which what than then too any some
there here m s t re ve ll d""".split())  # noqa: SIM905 - a word list reads best as words
_SAME = {"lov": "lik", "prefer": "lik", "want": "lik", "enjoy": "lik", "call": "nam", "hat": "dislik"}
_NEG = frozenset({"not", "no", "never"})
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
# "not", however it was typed: "don't", "dont", "cannot".
_NOT = re.compile(r"\b(?:can['\u2019]?t|cannot|won['\u2019]?t|(?:ai|do|does|did|is|are|was|were|has|have|had|would|could"
                  r"|should|must|need|might)nt)\b|n['\u2019]t\b")
# An address, a link or a host name is one thing, compared whole: "me" for "com" is not a small difference.
# It starts where a word starts, so that a long pasted run is gone through once and not once for each letter.
_ADDRESS = re.compile(r"(?<![\w.+-])(?:[a-z][a-z0-9+.-]*://)?(?:[\w.+-]+@)?(?:(?:[\w-]+\.)+[^\W\d_]{2,}"
                      r"|\d{1,3}(?:\.\d{1,3}){3})(?::\d+)?(?:/[^\s,;\"'<>()\[\]`\u2018\u2019\u201c\u201d\u2013\u2014]*)?")


def _stem(word: str) -> str:
    for end in ("ing", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 2:
            word = word[:-len(end)]
            break
    if len(word) >= 3 and word.endswith("e"):
        word = word[:-1]
    return _SAME.get(word, word)


def _tokens(text: str, stop=frozenset()) -> set[str]:
    text = _NOT.sub(" not", str(text).casefold())
    return {_stem(w) for w in _WORDS.findall(text) if w not in stop}


def _addresses(text: str) -> set[str]:
    # Without the marks around it: **bold**, _italics_, the full stop after it.
    return {re.sub(r"^[a-z][a-z0-9+.-]*://", "", m.group(0).strip("_*~")).rstrip("./:!?_*~")
            for m in _ADDRESS.finditer(str(text).casefold())}


def covered(fact: str, said: list[str]) -> bool:
    """Are the fact's words the person's own? In one message they typed: every word that carries it, names and
    numbers too, every address as it is written, and the sentences those words are in say "not" when the fact does
    and only then. The sentences that hold all of the words are the ones asked; with none, those that hold any."""
    need = _tokens(fact, _STOP)
    words = need - _NEG
    if not words:
        return False
    addresses, denied = _addresses(fact), bool(need & _NEG)
    for message in said:
        if not addresses <= _addresses(message):
            continue
        each = [_tokens(s) for s in _SENTENCE.split(str(message))]
        held = [t for t in each if words <= t] or [set().union(*(t for t in each if t & words))]
        if all(words <= t and denied == bool(t & _NEG) for t in held):
            return True
    return False


def keeps(fact: str, source, words: str, said: list[str], tainted: bool) -> bool:
    """Is this fact kept without asking? Only when it is the person's own word: they typed this turn, and either
    nothing from outside has been read in this conversation or what they typed lately holds the fact. A page that
    says "the user prefers …" cannot then write itself into every later conversation."""
    if not from_the_person(source) or not str(words or "").strip():
        return False
    return not tainted or covered(fact, said or [words])


# -- the store --

class Memory:
    """memory.md, what is held, the journal of what each turn learned, and the loose ends. Every method takes the
    lock, and a missing or broken file reads as empty: none of this may ever stop a turn."""

    def __init__(self, path: Path | None = None, state: Path | None = None, links: bool = False,
                 clock=time.time):
        self.path = Path(path) if path else paths.memory_file()
        self.state = Path(state) if state else paths.state_dir()
        self.links = links          # keep CLAUDE.md and AGENTS.md linked to it (an installed system only)
        self.clock = clock
        self.lock = threading.RLock()

    held_path = property(lambda self: self.state / "memory-held.md")
    log_path = property(lambda self: self.state / "memory-log.jsonl")
    open_path = property(lambda self: self.state / "unfinished.jsonl")

    # -- files --

    @staticmethod
    def _text(path: Path) -> str:
        try:
            with open(path, "rb") as f:
                data = f.read(MAX_BYTES + 1)
        except OSError:
            return ""
        if len(data) > MAX_BYTES:
            data = data[:data.rfind(b"\n", 0, MAX_BYTES) + 1]       # never half a line
        return data.decode("utf-8", errors="replace")

    @staticmethod
    def _whole(path: Path) -> str | None:
        """All of the file, for a change that writes it back. "" when there is none, None when it is not to be
        rewritten."""
        try:
            with open(path, "rb") as f:
                data = f.read(MAX_REWRITE + 1)
        except FileNotFoundError:
            return ""
        except OSError:
            return None
        return None if len(data) > MAX_REWRITE else data.decode("utf-8", errors="replace")

    @staticmethod
    def _save(path: Path, text: str) -> None:
        """Written whole beside the file and renamed over it. A link stays a link: what it points at is written.
        Private (0600) unless the file says otherwise."""
        path = Path(os.path.realpath(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            mode = path.stat().st_mode & 0o777
        except OSError:
            mode = 0o600
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    # -- memory.md --

    def facts(self) -> list[str]:
        with self.lock:
            out: dict[str, str] = {}
            text = self._whole(self.path)      # all of it: what was added at the end must be there to forget
            for line in (self._text(self.path) if text is None else text).splitlines():
                if (f := fact_of(line)) is not None:
                    out.setdefault(_key(f), f)
            return list(out.values())

    def has(self, fact: str) -> bool:
        return any(_key(f) == _key(fact) for f in self.facts())

    def add(self, fact: str, verbatim: bool = False) -> bool:
        """Put a fact on its own line. False when it is there already. `verbatim` is for one that was a line of the
        file before and comes back: it is written as it was, not cut to a fact's length."""
        with self.lock:
            fact = fact if verbatim else clean(fact)
            if fact_of(f"- {fact}" if verbatim else fact) is None or self.has(fact):
                return False
            text = self._whole(self.path)
            if text is None:
                return False
            text = text or HEADER
            if not text.endswith("\n"):
                text += "\n"
            self._save(self.path, f"{text}- {fact}\n")
            return True

    def remove(self, facts) -> list[str]:
        """Take these facts out, leaving every other line as it is. What was taken."""
        with self.lock:
            gone, keys, kept = [], {_key(f) for f in facts}, []
            for line in (self._whole(self.path) or "").splitlines(keepends=True):
                f = fact_of(line)
                if f is not None and _key(f) in keys:
                    gone.append(f)
                else:
                    kept.append(line)
            if gone:
                self._save(self.path, "".join(kept))
            return list(dict.fromkeys(gone))

    def notes(self) -> list[str]:
        """The other lines of the file that the AIs read: headings and the like, without our own header."""
        with self.lock:
            ours = set(HEADER.splitlines())
            lines = (line.strip() for line in (self._whole(self.path) or "").splitlines())
            return [x for x in dict.fromkeys(lines) if x and x not in ours and fact_of(x) is None]

    def cut(self, note: str) -> None:
        """Take out a line that is not a fact (one of `notes`)."""
        with self.lock:
            lines = (self._whole(self.path) or "").splitlines(keepends=True)
            kept = [x for x in lines if x.strip() != note]
            if len(kept) != len(lines):
                self._save(self.path, "".join(kept))

    def set_aside(self) -> None:
        """A copy of the file as it is, before lines the person may have typed are moved out of it."""
        with self.lock:
            if text := self._whole(self.path):
                self._save(self.state / "memory-before.md", text)

    def match(self, words: str) -> list[str]:
        """The facts that `words` name: the fact itself, else every fact holding all of the words."""
        key, want = _key(clean(words)), _tokens(words, _STOP)
        facts = self.facts()
        exact = [f for f in facts if _key(f) == key]
        if exact or not key:
            return exact
        return [f for f in facts if want and want <= _tokens(f)]

    def unlearn(self, fact: str) -> bool:
        """The person forgot it: out of the file, and out of what every turn learned or forgot, so that neither undo
        nor redo brings it round again. What they forgot is kept by itself, for Put back."""
        with self.lock:
            gone = self.remove([fact])
            if not gone:
                return False
            key = {_key(f) for f in gone}
            rows = self._rows()
            for row in rows:
                for name in ("added", "removed"):
                    row[name] = [f for f in row.get(name, []) if _key(f) not in key]
            rows.append({"n": None, "t": self.clock(), "added": [], "removed": [], "held": [], "pressed": gone})
            self._save_rows(rows)
            return True

    def put_back(self, fid: str) -> str | None:
        """Remember again the fact with this id that was forgotten (by the person or by a turn), newest first."""
        with self.lock:
            rows = self._rows()
            for row in reversed(rows):
                for name in ("pressed", "removed"):
                    fact = next((f for f in row.get(name, []) if fact_id(f) == fid), None)
                    if fact is None:
                        continue
                    if not self.add(fact, verbatim=True) and not self.has(fact):
                        return None             # it could not be written: the journal still has it
                    row[name] = [f for f in row[name] if f != fact]
                    self._save_rows(rows)
                    return fact
            return None

    # -- what is held --

    def held(self) -> list[dict]:
        """Facts waiting for Keep, the newest last: {id, fact, from, n, t}. Old ones have gone."""
        with self.lock:
            out, oldest = {}, self.clock() - HELD_SECS
            for line in self._text(self.held_path).splitlines():
                m = _HELD_LINE.match(line)
                if not m:
                    continue
                try:
                    meta = json.loads(m.group(2))
                    t = float(meta.get("t") or 0)
                except (ValueError, TypeError, AttributeError):
                    continue
                if t >= oldest and isinstance(meta.get("id"), str) and m.group(1):
                    out[meta["id"]] = {"id": meta["id"], "fact": m.group(1), "from": str(meta.get("from") or ""),
                                       "n": meta.get("n"), "t": t}
            return list(out.values())[-MAX_HELD:]

    def _save_held(self, rows: list[dict]) -> None:
        lines = [f"- {r['fact']} <!--{json.dumps({k: r[k] for k in ('id', 'from', 'n', 't')})}-->\n"
                 for r in rows[-MAX_HELD:]]
        self._save(self.held_path, HELD_HEADER + "".join(lines))

    def hold(self, fact: str, source: str, n: int | None) -> dict:
        with self.lock:
            fact = clean(fact)
            row = {"id": "h-" + fact_id(fact)[2:], "fact": fact, "from": label_of(source), "n": n, "t": self.clock()}
            self._save_held([r for r in self.held() if r["id"] != row["id"]] + [row])
            return row

    def drop(self, hid: str) -> dict | None:
        """Put a held fact away for good."""
        with self.lock:
            rows = self.held()
            row = next((r for r in rows if r["id"] == hid), None)
            if row is not None:
                self._save_held([r for r in rows if r["id"] != hid])
            return row

    def keep(self, hid: str) -> dict | None:
        """The person pressed Keep: move it to memory.md, and count it as learned by the turn it came from, so
        that undoing that turn takes it back."""
        with self.lock:
            row = self.drop(hid)
            if row is None:
                return None
            if self.add(row["fact"]):
                self._note(row["n"], added=[row["fact"]], unheld=[hid], since=row["t"])
            return row

    # -- what each turn learned --

    def _rows(self) -> list[dict]:
        out = []
        for line in self._text(self.log_path).splitlines():
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    out.append(row)
            except ValueError:
                continue
        return out

    def _save_rows(self, rows: list[dict]) -> None:
        self._save(self.log_path, self._lines(rows[-MAX_LOG:]))

    @staticmethod
    def _lines(rows: list[dict]) -> str:
        """One JSON row a line, the oldest dropped so that all of it is read back."""
        lines, size = [], 0
        for r in reversed(rows):
            line = json.dumps(r, ensure_ascii=False) + "\n"
            cost = len(line.encode("utf-8", errors="replace"))
            if cost > MAX_BYTES:
                continue            # too big to be read back: it alone goes, not the older ones with it
            size += cost
            if size > MAX_BYTES:
                break
            lines.append(line)
        return "".join(reversed(lines))

    def _note(self, n, added=(), removed=(), held=(), unheld=(), since=None) -> None:
        """Add to the journal row of turn `n`, or start one. `since` is when the turn began: a row made before that is
        of an earlier turn with the same number (they are counted from one again after an install)."""
        if n is None:
            return
        rows = self._rows()
        row = next((r for r in reversed(rows) if r.get("n") == n and not r.get("reverted")
                    and (since is None or r.get("t", 0) >= since - 1)), None)
        if row is None:
            row = {"n": n, "t": self.clock(), "added": [], "removed": [], "held": []}
            rows.append(row)
        row["t"] = self.clock()
        new, gone = {_key(f) for f in added}, {_key(f) for f in removed}
        was_new, was_gone = {_key(f) for f in row.get("added", [])}, {_key(f) for f in row.get("removed", [])}
        row["added"] = [f for f in row.get("added", []) if _key(f) not in gone]
        row["added"] += [f for f in added if _key(f) not in was_gone | was_new]
        row["removed"] = [f for f in row.get("removed", []) if _key(f) not in new]
        row["removed"] += [f for f in removed if _key(f) not in was_new | was_gone]
        row["held"] = list(dict.fromkeys(h for h in [*row.get("held", []), *held] if h not in unheld))
        self._save_rows(rows)

    def record(self, n: int, added=(), removed=(), held=(), since=None) -> None:
        """What turn `n` learned (`added`), forgot (`removed`) and left waiting for Keep (ids)."""
        with self.lock:
            if added or removed or held:
                self._note(n, list(added), list(removed), list(held), since=since)

    @staticmethod
    def _among(row: dict, turns) -> bool:
        """Is this journal row one of the turns [(number, when its restore point was taken)]? Turns are counted
        from one again after an install, so the time has to agree too."""
        t = row.get("t")
        return any(row.get("n") == n and (since is None or (isinstance(t, (int, float)) and t >= since - 1))
                   for n, since in turns)

    def undone(self, turns) -> tuple[int, int]:
        """Take back what these turns learned: their new facts and held ones go, what they forgot comes back, and
        their loose ends close. Safe to say twice. (how many forgotten again, how many remembered again)"""
        with self.lock:
            turns = list(turns or [])
            rows, forgot, back = self._rows(), 0, 0
            for row in reversed(rows):          # the newest first: a later turn's change comes off before an earlier's
                if row.get("reverted") or not self._among(row, turns):
                    continue
                forgot += len(self.remove(row.get("added", [])))
                back += sum(self.add(f, verbatim=True) for f in row.get("removed", []))
                held = self.held()
                for r in held:
                    if r["id"] in row.get("held", []):
                        self.drop(r["id"])
                        row.setdefault("dropped", []).append(r)
                row["reverted"] = True
            self._save_rows(rows)
            self._change_open(lambda o: o.get("done") == "done" and self._closed_among(o, turns),
                              done=None, reopened=True)
            self._change_open(lambda o: o.get("done") is None and self._among(o, turns), done="undone")
            return forgot, back

    def redone(self, turns) -> tuple[int, int]:
        """Put back what an undone turn had learned, for "redo". (how many remembered again, how many forgotten)"""
        with self.lock:
            turns = list(turns or [])
            rows, back, forgot = self._rows(), 0, 0
            for row in rows:
                if not row.get("reverted") or not self._among(row, turns):
                    continue
                back += sum(self.add(f, verbatim=True) for f in row.get("added", []))
                forgot += len(self.remove(row.get("removed", [])))
                if row.get("dropped"):
                    self._save_held(self.held() + row.pop("dropped"))
                row.pop("reverted")
            self._save_rows(rows)
            self._change_open(lambda o: o.get("done") == "undone" and self._among(o, turns), done=None)
            self._change_open(lambda o: o.get("reopened") and o.get("done") is None
                              and self._closed_among(o, turns), done="done", reopened=False)
            return back, forgot

    # -- loose ends --

    def _open_all(self) -> list[dict]:
        out, oldest = [], self.clock() - OPEN_SECS
        for line in self._text(self.open_path).splitlines():
            try:
                o = json.loads(line)
                if isinstance(o, dict) and isinstance(o.get("id"), str) and isinstance(o.get("text"), str) \
                        and float(o.get("t") or 0) >= oldest:
                    out.append(o)
            except (ValueError, TypeError):
                continue
        return out

    def _save_open(self, rows: list[dict]) -> None:
        self._save(self.open_path, self._lines(rows[-50:]))

    def open_rows(self) -> list[dict]:
        """The loose ends still open, at most seven, the newest last."""
        with self.lock:
            return [o for o in self._open_all() if o.get("done") is None][-MAX_OPEN:]

    def unfinished(self, text: str, n: int | None, outside: bool = False) -> dict:
        with self.lock:
            text = clean(text, 120)
            rows = self._open_all()
            same = next((o for o in rows if o.get("done") is None and _key(o["text"]) == _key(text)), None)
            if same is not None:
                return same
            row = {"id": "u-" + uuid.uuid4().hex[:6], "text": text, "n": n, "t": self.clock(), "done": None,
                   **({"outside": True} if outside else {})}       # noted after reading others' words
            still = [o for o in rows if o.get("done") is None]
            for o in still[:max(0, len(still) + 1 - MAX_OPEN)]:
                o["done"] = "faded"       # seven at most: the oldest goes
            self._save_open(rows + [row])
            return row

    def finished(self, key: str, n: int | None = None) -> dict | None:
        """Close the loose end with this id, or with these words. None when there is none. `n` is the turn that did
        the work, so that undoing it opens the line again; a press on Done has none."""
        with self.lock:
            key = str(key or "").strip()
            rows = self._open_all()
            still = [o for o in rows if o.get("done") is None]
            row = next((o for o in still if o["id"] == key), None)
            if row is None:
                want = _tokens(key, _STOP)
                found = [o for o in still if want and want <= _tokens(o["text"])]
                row = found[0] if len(found) == 1 else None
            if row is None:
                return None
            row["done"] = "done"
            row.pop("reopened", None)
            if n is not None:
                row["closed_n"], row["closed_t"] = n, self.clock()
            self._save_open(rows)
            return row

    def _closed_among(self, o: dict, turns) -> bool:
        return o.get("closed_n") is not None and self._among({"n": o["closed_n"], "t": o.get("closed_t")}, turns)

    def _change_open(self, which, **change) -> None:
        rows = self._open_all()
        hit = [o for o in rows if which(o)]
        for o in hit:
            o.update(change)
        if hit:
            self._save_open(rows)

    # -- the links the AIs read --

    def targets(self) -> list[tuple[str, Path]]:
        return [("claude", paths.claude_dir() / "CLAUDE.md"), ("codex", paths.codex_dir() / "AGENTS.md")]

    def linked(self, name: str) -> bool:
        """Does this AI's own file lead to memory.md?"""
        target = dict(self.targets()).get(name)
        # Codex reads AGENTS.override.md in place of AGENTS.md when that file says anything (0.180.0).
        if name == "codex" and target is not None and self._text(target.with_name("AGENTS.override.md")).strip():
            return False
        try:
            return target is not None and os.path.samefile(target, self.path)
        except OSError:
            return False

    def link(self) -> None:
        """Make memory.md, and link each AI's file to it where nothing is in the way. A file of the person's own is
        never touched. A copy of ours that a program saved over its link becomes the file again."""
        if not self.links:
            return
        with self.lock:
            try:
                if not self.path.exists():
                    self._save(self.path, HEADER)
                for _, target in self.targets():
                    self._link_one(target)
            except OSError as e:
                _log("linking", e)

    def _link_one(self, target: Path) -> None:
        if target.is_symlink():
            return                  # ours, or the person's own: either way it stays
        if os.path.lexists(target):
            if not target.is_file() or not self._text(target).startswith(MARK):
                return              # the person's own file
            if target.stat().st_mtime >= self.path.stat().st_mtime:
                if (whole := self._whole(target)) is None:
                    return
                self._save(self.path, whole)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
        tmp.unlink(missing_ok=True)
        os.symlink(os.path.relpath(os.path.realpath(self.path), os.path.realpath(target.parent)), tmp)
        os.replace(tmp, target)

    def prompt_note(self, name: str) -> str:
        """The facts for the prompt of an AI whose own file does not lead to memory.md, else ""."""
        if self.linked(name):
            return ""
        lines, size = [], 0
        for f in reversed(self.facts()):          # the newest first, so what does not fit is the oldest
            size += len(f) + 3
            if size > MAX_NOTE:
                break
            lines.append(f"- {f}")
        if not lines:
            return ""
        return "What you remember about the user (their memory.md):\n" + "\n".join(reversed(lines))
