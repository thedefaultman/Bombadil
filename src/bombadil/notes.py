"""Notes: a leading "note:" typed into the pill, written into a plain Markdown file in ~/Notes with no model and no
network (docs/architecture/notes.md).

    note: Leo owns the empty state     ->  ~/Notes/2026-10-05 Design review.md    "Noted in Design review."
    note: call the bank                ->  ~/Notes/2026-10-05.md                  "Noted in today's notes."

Why it is shaped this way:

- The file is the person's and plain: Markdown that anything opens, one per meeting or per day, named so that a
  folder listing reads in order. Nothing keeps a second copy, and there is no Notes app.
- A note only ever adds to a file. Taking one back removes exactly what was added, after looking that it is still
  there, so what was written since (by the person, or by the agent) is never lost.
- A meeting's title is somebody else's words. It stands where a name stands, in the file's name, its heading and
  the line, cleaned and cut short, and never in words the agent is asked.
"""

import os
import re
import stat
import tempfile
import threading
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from . import homeundo, paths, today

WORD = "note"                       # alone, it opens the file a note would go to (or today's)
PREFIX = re.compile(r"\s*note\s*:(.*)\Z", re.IGNORECASE | re.DOTALL)

DAYS = today.DAYS
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")

SOON = 5 * 60                       # a meeting that begins within this is the one you are in, as its line says
OVERRUN = 5 * 60                    # and so is one that ended this long ago, while nothing else is on
RIGHT_AFTER = 5 * 60                # a typed "undo" means the last note for this long, if nothing else was done since
NONE_YET = "No notes yet today. Type note: and a line."     # the word "note" when there is no file of today to open
NAME_BYTES = 120                    # of a meeting's title in a file name, so that the date and ".md" still fit
SAID = 60                           # characters of a title in the line

_UNSAFE = re.compile(r'[\x00-\x1f\x7f-\x9f/\\:*?"<>|]+')
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def folder() -> Path:
    return paths.notes_dir()


def body(text: str) -> str | None:
    """What a "note:" line says, "" when it says nothing, None when the line is not one. Case, punctuation and every
    script stay as typed; only control characters and the blank ends go."""
    m = PREFIX.match(str(text))
    return None if m is None else clean(m[1])


def clean(text: str) -> str:
    lines = [_CONTROL.sub("", line).rstrip() for line in str(text).replace("\r\n", "\n").replace("\r", "\n")
             .split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if lines:
        lines[0] = lines[0].lstrip()
    return "\n".join(lines)


# -- which file --

@dataclass(frozen=True)
class Place:
    path: Path
    name: str         # what the line says: "Design review", "today's notes", "the 10:00 meeting"
    heading: str      # what a new file starts with


def _date(when: datetime) -> str:
    return f"{DAYS[when.weekday()]} {when.day} {MONTHS[when.month - 1]} {when.year}"


def day_place(when: datetime) -> Place:
    return Place(folder() / f"{when:%Y-%m-%d}.md", "today's notes", f"# {_date(when)}\n\n")


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _file_name(title: str) -> str:
    """A title as part of a file's name: no separators, no odd characters, not too long, never a hidden file."""
    name = " ".join(_UNSAFE.sub(" ", title).split()).strip(" .")
    while len(name.encode("utf-8", "replace")) > NAME_BYTES:
        name = name[:-1].rstrip(" .")
    return name


def meeting_place(event: dict) -> Place:
    start = datetime.fromtimestamp(event["start"])     # noqa: DTZ006  (the person's own clock, as the day shows it)
    end = datetime.fromtimestamp(event["end"])         # noqa: DTZ006
    title = today.title_of(event)
    file = _file_name(title)
    if not file:
        file, title = f"Meeting {start:%H.%M}", ""
    name = _short(title, SAID) if title else f"the {start:%H:%M} meeting"
    heading = f"# {title or 'Meeting'}\n\n{_date(start)}, {start:%H:%M} to {end:%H:%M}\n\n"
    return Place(folder() / f"{start:%Y-%m-%d} {file}.md", name, heading)


def meeting_now(events, now: float, tz=None) -> dict | None:
    """The meeting a note taken at `now` belongs to, among what the calendar copy says is on: one under way, else one
    that begins within `SOON`, else one that ended within `OVERRUN`. Of several under way, the one that began last.
    A day-long thing, something due and time marked free are not meetings."""
    blocks = today.meetings_of(events, tz)
    running = [e for e in blocks if e["start"] <= now < e["end"]]
    if running:
        return max(running, key=lambda e: (e["start"], -(e["end"] - e["start"])))
    soon = [e for e in blocks if now < e["start"] <= now + SOON]
    if soon:
        return min(soon, key=lambda e: e["start"])
    ended = [e for e in blocks if now - OVERRUN < e["end"] <= now]
    return max(ended, key=lambda e: e["end"]) if ended else None


# -- writing and taking back --

@dataclass(frozen=True)
class Note:
    """One line written, and enough to take it back."""
    id: str
    place: Place
    entry: bytes        # the line itself
    written: bytes      # all that was added: the line, and the heading of a file it started
    created: bool       # the file was not there before

    @property
    def path(self) -> Path:
        return self.place.path

    @property
    def name(self) -> str:
        return self.place.name


class Gone(OSError):
    """The note is not where it was written."""


def _replace(path: Path, data: bytes) -> None:
    """Write through a temporary file and rename, keeping the file's mode (and a link, what it points at)."""
    path = Path(os.path.realpath(path))
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


_LOCK = threading.Lock()     # two notes, or a note and its Undo, never work on a file at once


def _entry(text: str, when: datetime) -> str:
    first, *rest = text.split("\n")
    return f"- {when:%H:%M} {first}\n" + "".join(f"  {line}\n" for line in rest)


def _open(path: Path) -> tuple[int, bool]:
    """(a descriptor that only appends, whether this made the file)."""
    flags = os.O_RDWR | os.O_APPEND | os.O_CLOEXEC
    try:
        return os.open(path, flags | os.O_CREAT | os.O_EXCL, 0o644), True
    except FileExistsError:
        return os.open(path, flags), False


def _append(place: Place, entry: str) -> tuple[bytes, bool]:
    """Add `entry` at the end of the file, with its heading if it is empty. (what was added, made it)."""
    place.path.parent.mkdir(parents=True, exist_ok=True)
    fd, created = _open(place.path)
    data, done = b"", 0
    try:
        size = os.fstat(fd).st_size
        if size == 0:
            before = place.heading
        else:
            before = "" if os.pread(fd, 1, size - 1) == b"\n" else "\n"
        data = (before + entry).encode("utf-8", "replace")
        while done < len(data):
            done += os.write(fd, data[done:])
    except OSError:
        if created and not done:      # an empty file of ours is no note
            place.path.unlink(missing_ok=True)
        raise
    finally:
        os.close(fd)
    return data, created


def add(place: Place, text: str, when: datetime, ident: str) -> Note:
    entry = _entry(text, when)
    with _LOCK:
        written, created = _append(place, entry)
        homeundo.own_write(place.path)
    return Note(ident, place, entry.encode("utf-8", "replace"), written, created)


def take_back(note: Note) -> None:
    """Remove what `add` added, and nothing else. Raises Gone when it is not there any more."""
    with _LOCK:
        path = note.path
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise Gone("its file is not there any more") from None
        keep = len(data) - len(note.written)
        # The end of the file is what was added only if it still starts a line of its own: a line the person has
        # quoted or indented since ends the same way, and is theirs.
        if data.endswith(note.written) and (not keep or note.written.startswith(b"\n") or data[keep - 1:keep] == b"\n"):
            if not keep and note.created and not path.is_symlink():     # (a link put there since is the person's)
                path.unlink()
            else:
                os.truncate(path, keep)
            homeundo.own_write(path)
            return
        at = data.rfind(note.entry)
        while at > 0 and data[at - 1:at] != b"\n":      # a whole line, not the end of a longer one
            at = data.rfind(note.entry, 0, at)
        if at < 0:
            raise Gone("the note changed since it was written")
        _replace(path, data[:at] + data[at + len(note.entry):])
        homeundo.own_write(path)


def put_back(note: Note) -> Note:
    """Write a note that was taken back again, as it was."""
    with _LOCK:
        written, created = _append(note.place, note.entry.decode("utf-8", "replace"))
        homeundo.own_write(note.path)
    return replace(note, written=written, created=created)


def file_to_open(place: Place, when: datetime) -> Path | None:
    """What the word "note" opens: the file a note would go to now, else today's day file, else whichever of
    today's meeting files was written last; None when there is none."""
    day = day_place(when).path
    for path in (place.path, day):
        if path.is_file():
            return path
    today_files = [p for p in day.parent.glob(f"{when:%Y-%m-%d}*.md") if p.is_file()]
    return max(today_files, key=lambda p: p.stat().st_mtime, default=None)
