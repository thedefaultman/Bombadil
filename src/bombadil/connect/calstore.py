"""calendar.db: the copy of the person's calendars (docs/CALENDAR.md, "The line"), beside connect.db.

One row per calendar (its name, whose it is, when it was last read, how far the copy goes) and one per event of the
window. It is the one thing in the service's folder that holds what other people wrote, so Disconnect takes the words
out of the file and not only out of the tables (`forget`).

Why it is shaped this way:

- It is a cache. The next look brings back everything in it, so a file that is damaged, or of another version than
  this code's, is deleted and made again, and one that cannot be made at all is kept in memory. connect.db is the
  opposite (store.py): it holds the only copy of the keys, and is never replaced.
- What the person disconnected goes, whatever stands in the way. Deleting rows needs room on the disk and deleting the
  file needs none, so where the rows will not go the whole copy does, and the next looks bring the others back.
- A look replaces a calendar's events whole, in one transaction, so a reader never sees half of one. What was there
  is compared first: most looks change nothing, and then nothing is written and nobody is told.
- An all-day event starts at midnight in the machine's own zone, so sorting by the start puts it first in its day, and
  the order of an answer needs no zone here. What began before the time asked for counts as beginning with it.

What is put in has been through `protocol.clean_event`; nothing here looks at it again. A calendar can be 30 MB of
words, so the service asks for all of this from a thread of its own and not from its loop.
"""

import contextlib
import json
import os
import sqlite3
import threading
from pathlib import Path

from .protocol import log
from .store import private_directory

SCHEMA_VERSION = 2
BUSY_MS = 2000
# What SQLite says when the trouble is around the file and not in it: making it again would only lose the copy.
_NOT_THE_FILE = (sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED,
                 sqlite3.SQLITE_READONLY, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_NOMEM, sqlite3.SQLITE_PERM)
ANSWER_MAX = 900_000         # characters of events in one answer, which is one line of at most a megabyte

SCHEMA = """
CREATE TABLE calendars(
  connection TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  provider TEXT NOT NULL DEFAULT '',
  as_of REAL NOT NULL DEFAULT 0,
  first_read REAL NOT NULL DEFAULT 0,
  page TEXT NOT NULL DEFAULT '',
  until REAL NOT NULL DEFAULT 0
) WITHOUT ROWID;
CREATE TABLE events(
  ref TEXT PRIMARY KEY,
  connection TEXT NOT NULL,
  start REAL NOT NULL,
  end REAL NOT NULL,
  all_day INTEGER NOT NULL,
  body TEXT NOT NULL,
  notes TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX events_time ON events(start, end);
CREATE INDEX events_connection ON events(connection);
"""


def _around(e: Exception) -> bool:
    """Whether what went wrong is around the file and not in it. A file that is not this user's to open is of no use
    where it is, so that one is as good as damaged."""
    if isinstance(e, OSError):
        return not isinstance(e, PermissionError)
    return getattr(e, "sqlite_errorcode", 0) & 0xFF in _NOT_THE_FILE


class CalStore:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.remade = 0             # how often the file was made again since: each time every calendar's copy went
        self._in_memory = False
        self.db: sqlite3.Connection = self._open()

    # -- the file --

    def _open(self) -> sqlite3.Connection:
        """The file, made again when it is not one this code can use. With trouble that is around it (a full disk, a
        lock) it is left for the next start, and the copy is in memory until then."""
        self._in_memory = False
        for again in (False, True):
            try:
                return self._connect()
            except (sqlite3.Error, OSError) as e:
                self._in_memory = again or _around(e)
                log(f"{self.path.name} cannot be used ({type(e).__name__})"
                    + ("; the calendar copy is kept in memory" if self._in_memory else "; making it again"))
                if self._in_memory:
                    break
                self._delete()
        return self._prepare(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False))

    def _connect(self) -> sqlite3.Connection:
        private_directory(self.path.parent)
        os.close(os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600))
        os.chmod(self.path, 0o600)
        return self._prepare(sqlite3.connect(self.path, timeout=BUSY_MS / 1000, isolation_level=None,
                                             check_same_thread=False))

    @staticmethod
    def _prepare(db: sqlite3.Connection) -> sqlite3.Connection:
        try:
            db.row_factory = sqlite3.Row
            db.execute(f"PRAGMA busy_timeout={BUSY_MS}")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute("PRAGMA secure_delete=ON")      # what is deleted is written over, not only let go of
            (version,) = db.execute("PRAGMA user_version").fetchone()
            if version not in (0, 1, SCHEMA_VERSION):
                raise sqlite3.DatabaseError("another version")
            if version < SCHEMA_VERSION:     # version 1 is the same but for `until`, which 0 says is not known
                made = "ALTER TABLE calendars ADD COLUMN until REAL NOT NULL DEFAULT 0;" if version else SCHEMA
                db.executescript(f"BEGIN IMMEDIATE;{made}PRAGMA user_version={SCHEMA_VERSION};COMMIT;")
            if [row[0] for row in db.execute("PRAGMA quick_check(1)")] != ["ok"]:
                raise sqlite3.DatabaseError("damaged")
            db.execute("SELECT connection, name, provider, as_of, first_read, page, until FROM calendars LIMIT 1").fetchone()
            db.execute("SELECT ref, connection, start, end, all_day, body, notes FROM events LIMIT 1").fetchone()
        except BaseException:
            db.close()
            raise
        return db

    def _delete(self) -> None:
        for end in ("", "-wal", "-shm", "-journal"):
            with contextlib.suppress(OSError):
                os.unlink(f"{self.path}{end}")

    def _start_over(self) -> None:
        with self._lock:
            self.db.close()
            self._delete()
            self.db = self._open()
            self.remade += 1

    def _do(self, work):
        """`work()` in one transaction. A file that turns out to be damaged in the middle of it is made again, empty,
        and asked once more. A full disk and its like (_NOT_THE_FILE) are the caller's to hear of."""
        with self._lock:
            for again in (False, True):
                try:
                    self.db.execute("BEGIN")
                    try:
                        result = work()
                        self.db.execute("COMMIT")
                    except BaseException:
                        with contextlib.suppress(sqlite3.Error):
                            self.db.execute("ROLLBACK")
                        raise
                    return result
                except (sqlite3.DatabaseError, ValueError) as e:
                    if again or isinstance(e, sqlite3.ProgrammingError) or _around(e):
                        raise
                    log(f"{self.path.name} is damaged; making it again")
                    self._start_over()

    def close(self) -> None:
        with self._lock:
            self.db.close()

    # -- calendars --

    def calendar(self, connection: str) -> dict | None:
        """{"name", "provider", "as_of", "first_read", "page", "until"} of one calendar, or None when nothing is known of
        it. `as_of` is 0 when it was never read, and `until` when it is not known how far the copy goes."""
        row = self._do(lambda: self.db.execute("SELECT name, provider, as_of, first_read, page, until FROM calendars "
                                               "WHERE connection = ?", (connection,)).fetchone())
        return dict(row) if row is not None else None

    def replace(self, connection: str, events: list[dict], *, name: str, provider: str, as_of: float,
                until: float) -> bool:
        """What a look read, in place of everything that was kept of this calendar: every event up to `until`. True when
        its events are not the ones that were here, or when this is the first time it was read."""
        rows = {}
        for event in events:
            body = {k: v for k, v in event.items() if k not in ("notes", "calendar")}
            rows.setdefault(event["ref"], (connection, event["start"], event["end"], int(event["all_day"]),
                                           json.dumps(body, ensure_ascii=False), event["notes"]))

        def work() -> bool:
            known = self.db.execute("SELECT first_read FROM calendars WHERE connection = ?", (connection,)).fetchone()
            first = known is None or not known["first_read"]
            kept = {r["ref"]: tuple(r)[1:] for r in self.db.execute(
                "SELECT ref, connection, start, end, all_day, body, notes FROM events WHERE connection = ?",
                (connection,))}
            if kept != rows:
                self.db.execute("DELETE FROM events WHERE connection = ?", (connection,))
                self.db.executemany("INSERT INTO events(ref, connection, start, end, all_day, body, notes) "
                                    "VALUES(?, ?, ?, ?, ?, ?, ?)", [(ref, *row) for ref, row in rows.items()])
            self.db.execute("INSERT INTO calendars(connection, name, provider, as_of, first_read, until) "
                            "VALUES(?1, ?2, ?3, ?4, ?4, ?5) ON CONFLICT(connection) DO UPDATE SET name = ?2, "
                            "provider = ?3, as_of = ?4, page = '', until = ?5, "
                            "first_read = CASE first_read WHEN 0 THEN ?4 ELSE first_read END",
                            (connection, name, provider, as_of, until))
            return first or kept != rows
        return self._do(work)

    def touch(self, connection: str, as_of: float) -> bool:
        """The calendar was looked at again and is as it was, so the copy goes as far as it did. False when there is no
        copy of it here to say that of."""
        return self._do(lambda: self.db.execute("UPDATE calendars SET as_of = ? WHERE connection = ? AND first_read > 0",
                                                (as_of, connection)).rowcount) > 0

    def set_page(self, connection: str, page: str, provider: str) -> bool:
        """This calendar hides its link, so all that is kept is its page. True when that let go of events."""
        def work() -> bool:
            gone = self.db.execute("DELETE FROM events WHERE connection = ?", (connection,)).rowcount
            self.db.execute("INSERT INTO calendars(connection, provider, page) VALUES(?1, ?2, ?3) "
                            "ON CONFLICT(connection) DO UPDATE SET provider = ?2, page = ?3, as_of = 0, first_read = 0, "
                            "until = 0",
                            (connection, provider, page))
            return gone > 0
        return self._do(work)

    def forget(self, connection: str) -> None:
        """Everything of one calendar, out of the file as well: what was deleted is written over, and the log that
        still holds it is folded in and cut to nothing. When that cannot be done, the file goes."""
        def work() -> None:
            self.db.execute("DELETE FROM events WHERE connection = ?", (connection,))
            self.db.execute("DELETE FROM calendars WHERE connection = ?", (connection,))
        with self._lock:
            if self._in_memory:
                self._delete()     # a file that could not be used, and was left, may hold this calendar too
            with self._or_start_over():
                self._do(work)
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def keep_only(self, connections) -> None:
        """Forget every calendar that is not one of these: a service that stopped in the middle of a Disconnect may
        have left the copy of a connection that is gone. No trouble with the copy keeps the service from starting."""
        known = []
        with self._or_start_over():
            known = self._do(lambda: [r[0] for r in self.db.execute(
                "SELECT connection FROM calendars UNION SELECT connection FROM events")])
        for connection in known:
            if connection not in connections:
                self.forget(connection)

    @contextlib.contextmanager
    def _or_start_over(self):
        try:
            yield
        except sqlite3.Error as e:
            log(f"{self.path.name} did not let go of a calendar ({type(e).__name__}); making it again")
            self._start_over()

    # -- events --

    def events(self, start: float, end: float, limit: int, connections=None) -> tuple[list[dict], bool]:
        """(events of these calendars, or of all, without their notes, whether there are more): every one that overlaps
        `start` to `end`, all-day ones first within a day, then by start. A moment overlaps also when it is `start` or
        `end`: what is due at midnight is on the day that ends then."""
        def work() -> tuple[list[dict], bool]:
            rows = self.db.execute(
                "SELECT body FROM events WHERE start <= :b AND (start < :b OR end = :b) AND (end > :a OR start >= :a) "
                "AND (:c IS NULL OR connection IN (SELECT value FROM json_each(:c))) "
                "ORDER BY MAX(start, :a), all_day DESC, start, ref LIMIT :n",
                {"a": start, "b": end, "c": None if connections is None else json.dumps(list(connections)),
                 "n": limit + 1}).fetchall()
            out, room = [], ANSWER_MAX
            for row in rows[:limit]:
                room -= len(row["body"])
                if room < 0:
                    break
                out.append({**json.loads(row["body"]), "notes": ""})
            return out, len(out) < len(rows)
        return self._do(work)

    def event(self, ref: str) -> dict | None:
        """One event with its notes, or None when it is not in the copy."""
        def work() -> dict | None:
            row = self.db.execute("SELECT body, notes FROM events WHERE ref = ?", (ref,)).fetchone()
            return {**json.loads(row["body"]), "notes": row["notes"]} if row is not None else None
        return self._do(work)
