"""What the desktop shows of the way back (docs/architecture/recovery.md): the card with the disk's recovery
key, and the one line after a start that went back by itself.

The key reaches only the bar. It is read with `sudo -n bombadil-recovery-key`, goes to the clients that said
they are the bar as a `recovery_key` message, and nowhere else: no event, notice, log, state file or note to
the model carries it, and the bar puts the card away while a turn runs, so a screenshot does not catch it.
agentd keeps it in memory only while the card is up.

The card comes at the first start and every start after until the person says "I saved it". "Later" puts it
away until the next start. The words "recovery key" and "new recovery key" bring it back.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys

from . import paths, recovery, snapshots
from .notices import MAX_LINE, one_line
from .standing import ROUTINE

COMMAND = "bombadil-recovery-key"
DELAY = 5.0      # after the bar connects, so the welcome line is said first
TIMEOUT = 60     # systemd-cryptenroll asks the disk for a slot, which takes a few seconds
CUT_OFF_BEFORE = 120   # a turn's restore point is made at most this long after its routine's run began

SAVED = "Saved. Say “new recovery key” to make a fresh one later."
PUT_AWAY = "Your recovery key stays on this computer until you say you saved it. Say “recovery key” to see it."
NOT_ENCRYPTED = "This disk is not encrypted, so there is no recovery key."
ALREADY_SAVED = "You saved your recovery key. Say “new recovery key” to make a fresh one."
NOT_HERE = "A recovery key belongs to an installed, encrypted Bombadil."


def run_key(op: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-n", COMMAND, op], capture_output=True, text=True, timeout=TIMEOUT, check=False)


class KeyCard:
    def __init__(self, agentd, runner=None, delay: float | None = None):
        self.agentd = agentd
        self.runner = runner
        self.delay = DELAY if delay is None else delay
        self.up: dict | None = None     # the message of the card while it is up
        self._serial = 0                # which card: a press names the one the person saw
        self.later = False              # put away until the next start
        self._lock = asyncio.Lock()     # one look at, or change of, the key at a time
        self._offering: asyncio.Task | None = None

    # -- the key ---------------------------------------------------------------------------------------

    def available(self) -> bool:
        if self.runner is not None:
            return True
        return os.environ.get("BOMBADIL_RECOVERY_CARD") != "0" and shutil.which(COMMAND) is not None

    async def _key(self, op: str) -> tuple[bool, dict, str]:
        """Run one operation of bombadil-recovery-key: (it worked, what it printed, why it did not)."""
        try:
            r = await asyncio.to_thread(self.runner or run_key, op)
        except (OSError, subprocess.SubprocessError) as e:
            return False, {}, type(e).__name__
        if r.returncode != 0:
            lines = (r.stderr or "").strip().splitlines()
            return False, {}, lines[-1][:200] if lines else ""
        if not r.stdout.strip():
            return True, {}, ""
        try:
            data = json.loads(r.stdout)
        except ValueError:
            return False, {}, "it answered something that is not JSON"
        return True, data if isinstance(data, dict) else {}, ""

    async def _show(self, again: bool) -> bool:
        """Read the key and put the card up. False when there is none to show."""
        ok, data, why = await self._key("show")
        if not ok:
            print(f"agentd: recovery key: {why}", file=sys.stderr)
        if not ok or not data.get("key"):
            return False
        await self._tell_bars(self._card(data, again))
        return True

    def _card(self, data: dict, again: bool) -> dict:
        self._serial += 1
        self.up = {"type": "recovery_key", "card": self._serial, "key": str(data["key"]),
                   "qr": list(data.get("qr") or []), "again": again}
        return self.up

    async def _fold(self) -> None:
        self.up = None
        await self._tell_bars({"type": "recovery_key", "key": None})

    async def _tell_bars(self, msg: dict) -> None:
        # Saying "bar" is not enough: a process inside a turn can write to the socket, and it must not get the key.
        for writer in list(self.agentd.voice.bars):
            if await self.agentd._persons(writer):
                await self.agentd._send(writer, msg)

    # -- the bar -----------------------------------------------------------------------------------------

    async def on_bar(self, writer) -> None:
        """A bar connected: give it the card that is up, or offer it once the welcome has been said."""
        if self.up is not None:
            await self.agentd._send(writer, self.up)
        elif not self.later and self.available() and (self._offering is None or self._offering.done()):
            self._offering = self.agentd._background(self._offer())

    async def _offer(self) -> None:
        await asyncio.sleep(self.delay)
        async with self._lock:
            if self.later or self.up is not None or not self.agentd.voice.bars:
                return
            ok, data, why = await self._key("status")
            if not ok:
                print(f"agentd: recovery key: {why}", file=sys.stderr)
            elif data.get("pending"):
                await self._show(again=False)

    async def handle(self, t: str, writer, card=None) -> None:
        """The card's two buttons, naming the card they are on. Only a bar's press by the person counts."""
        if writer not in self.agentd.voice.bars or not await self.agentd._persons(writer):
            return
        async with self._lock:
            if self.up is None or card != self.up["card"]:
                return   # a new key replaced that card: the new one has not been saved
            if t == "recovery_later":
                self.later = True
                await self._fold()
                await self._say(True, PUT_AWAY)
                return
            ok, _, why = await self._key("saved")
            if not ok:
                print(f"agentd: recovery key: {why}", file=sys.stderr)
                await self._tell_bars({**self.up, "problem": "Could not delete the saved copy. Try again."})
                return
            await self._fold()
            await self._say(True, SAVED)

    async def _say(self, ok: bool, text: str) -> None:
        await self.agentd.event("local", turn=None, action="recovery_key", phase="done", ok=ok, text=text)

    # -- the words ----------------------------------------------------------------------------------------

    def _after_turn(self) -> str:
        # The card waits for a running turn to end, so no screenshot of the turn's catches the key.
        if getattr(self.agentd, "current", None) is not None:
            return " when this turn ends"
        # Nor does it lie over the page they have, or the button there that waits for them (RecoveryCard.qml).
        hands = getattr(self.agentd, "hands", None)
        return " when you are done with the browser" if hands is not None and hands.wheel["on"] else ""

    async def word(self, kind: str) -> tuple[bool, str]:
        """"new recovery key" (kind "newkey") and "recovery key" (kind "showkey"): the line to say."""
        if not self.available():
            return False, NOT_HERE
        async with self._lock:
            if kind == "newkey":
                ok, data, why = await self._key("new")
                if not ok or not data.get("key"):
                    return False, why or "A new recovery key could not be made."
                self.later = False
                await self._tell_bars(self._card(data, again=True))
                return True, (f"New recovery key on the card{self._after_turn()}. "
                              "The old one no longer opens the disk.")
            ok, data, why = await self._key("status")
            if not ok:
                return False, why or "The recovery key could not be read."
            if not data.get("encrypted"):
                return True, NOT_ENCRYPTED
            if not data.get("pending") or not await self._show(again=False):
                return True, ALREADY_SAVED
            self.later = False
            return True, f"Your recovery key is on the card{self._after_turn()}."


class Recovered:
    """The line after a start that went back (bombadil-boot writes what it undid to note.json). Said at every
    start until the person puts it away."""

    def __init__(self, agentd, note_path=None, seen_path=None):
        self.agentd = agentd
        self.note_path = note_path or recovery.Paths().note
        self.seen_path = seen_path or paths.state_dir() / "recovery-seen"
        self.held_path = self.seen_path.with_name("recovery-held")   # what was paused for which way back
        self._notice: int | None = None
        self._note: dict = {}       # the one the line is about
        self._at: float | None = None
        self._waiting = False   # the line made room for others and comes back when there is a place

    def _read_note(self) -> dict | None:
        try:
            note = json.loads(self.note_path.read_text())
            str(note["id"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return note

    def note(self) -> dict | None:
        """What the last way back undid, when the person has not yet put it away."""
        note = self._read_note()
        if note is None:
            return None
        try:
            if self.seen_path.read_text().strip() == str(note["id"]):
                return None
        except OSError:
            pass
        return note

    def held(self, note: dict) -> dict[str, list[str]] | None:
        """What was done in Autopilot for this way back, by name: "paused", and "failed" for what could not be.
        None when that has not been looked at yet."""
        try:
            got = json.loads(self.held_path.read_text())
            if got["id"] != str(note["id"]):
                return None
            return {k: [str(n) for n in got[k]] for k in ("paused", "failed")}
        except (OSError, ValueError, KeyError, TypeError):
            return None

    async def hold_back(self) -> None:
        """Autopilot is kept in the home folder, which no way back changes. So once for each way back, what could
        do again what was taken back is paused (_could_redo). Paused, not stopped: the person can resume it. What
        could not be paused is tried again at the next start; what was paused is not paused a second time."""
        note = self._read_note()
        if note is None or not note.get("ok"):
            return
        done = self.held(note)
        if done is not None and not done["failed"]:
            return
        try:
            names = done["failed"] if done else await asyncio.to_thread(_could_redo, self.agentd.autopilot.standing, note)
        except Exception as e:  # noqa: BLE001 - agentd starts whatever Autopilot's folders hold
            print(f"agentd: after the way back: {type(e).__name__}: {e}", file=sys.stderr)
            return
        paused, failed = (list(done["paused"]) if done else []), []
        for name in names:
            worked = await self._pause(name)
            if worked is not None:
                (paused if worked else failed).append(name)
        try:
            self.held_path.parent.mkdir(parents=True, exist_ok=True)
            self.held_path.write_text(json.dumps({"id": str(note["id"]), "paused": paused, "failed": failed}) + "\n")
        except OSError as e:
            print(f"agentd: could not keep what was paused after the way back: {e}", file=sys.stderr)

    async def _pause(self, name: str) -> bool | None:
        """Pause one. None when there is nothing to pause."""
        standing = self.agentd.autopilot.standing
        try:
            item = await asyncio.to_thread(standing.get, name)
            if item is None or item.own or item.paused:
                return None
            worked, why = await self.agentd.autopilot.act(name, "pause", speak=False)
        except Exception as e:  # noqa: BLE001 - one item's trouble is not the next one's
            why = f"{type(e).__name__}: {e}"
            # It may be paused all the same: what failed can be what came after (a full disk under the log).
            item = await asyncio.to_thread(standing.get, name)
            worked = item is not None and item.paused
        if not worked:
            print(f"agentd: could not pause {name} after the way back: {why}", file=sys.stderr)
        return worked

    def _titles(self, names: list[str], paused: bool) -> list[str]:
        """The titles of those that are, now, paused or not: the person may have resumed or stopped one since."""
        items = [self.agentd.autopilot.standing.get(n) for n in names]
        return [i.title for i in items if i is not None and i.paused is paused]

    def _words(self) -> tuple[str, list[str], list[str]]:
        """The line as it stands now, what is paused for it and what could not be."""
        done = self.held(self._note) or {"paused": [], "failed": []}
        paused, failed = self._titles(done["paused"], True), self._titles(done["failed"], False)
        line = recovery.note_line(self._note)
        return line + _autopilot_words(line, paused, failed), paused, failed

    def say(self) -> None:
        note = self.note()
        if note is None:
            return
        self._note, self._at = note, self.agentd.notices.clock()
        line, paused, failed = self._words()
        self._post(line)
        undone = ", ".join(f"“{p}”" for p in note.get("undone") or [] if isinstance(p, str))
        said = f"at this start: {line}"
        if undone:
            said += f" Asks whose system changes were taken back: {undone}."
        if paused:
            said += f" Autopilot items paused because of it: {', '.join(paused)}. Resume one only when asked."
        if failed:
            said += f" These could not be paused and can still run: {', '.join(failed)}."
        if note.get("ok"):
            said += (" The system from before is kept; `sudo bombadil-rollback undone` puts it back at the next "
                     "restart. Do not do that unless asked, and say what broke before trying the same change again.")
        self.agentd._tell(said)

    def _post(self, line: str) -> None:
        self._waiting = False
        # Said again, it keeps the time it came about: it is not news that flashes over a running turn.
        self._notice = self.agentd.notices.post("recovery", line, "ask", ttl=0, keep=True, at=self._at)

    def notice_ended(self, notice_id: int, room: bool) -> None:
        """A notice, ours or another's, is off the screen. Ours, put away by the person, is not said again; one
        that only made `room` comes back when another notice ends and leaves a place."""
        if notice_id != self._notice:
            if self._waiting and not room and not self.agentd.notices.full():
                self._post(self._words()[0])
            return
        self._notice = None
        if room:
            self._waiting = True
            return
        try:
            self.seen_path.parent.mkdir(parents=True, exist_ok=True)
            self.seen_path.write_text(str(self._note.get("id", "")) + "\n")
        except OSError as e:
            print(f"agentd: could not remember that the recovery line was read: {e}", file=sys.stderr)


def _could_redo(standing, note: dict) -> list[str]:
    """The names in Autopilot that could do again what a way back took away: the routines whose runs changed the
    system, what the taken-back turns set up that runs something (a reminder does not), and a routine whose run
    was cut off in one of them, which has no row in the log to say what it did."""
    names = [n for n in note.get("routines") or [] if isinstance(n, str)]
    # (The note names the turn of each restore point; tasks that ran together share one, so theirs count too.)
    turns = [[n, since] for turn, since in note.get("turns") or [] for n in snapshots.together(turn)]
    for turn, since in turns:
        names += [i.name for i in standing.made_in(turn, since) if i.kind == ROUTINE or i.run]
    starts = [since for _, since in turns if since is not None]
    # A run that never said how it went, begun just before one of those restore points was made: cut off.
    names += [i.name for i in standing.items()
              if i.kind == ROUTINE and i.unfinished and i.spoke is not None
              and any(since - CUT_OFF_BEFORE <= i.spoke <= since + 2 for since in starts)]
    return list(dict.fromkeys(names))


def _named(titles: list[str], room: int) -> str:
    """Two titles and how many more, each cut so that the whole fits in `room` characters."""
    shown = titles[:2]
    more = f" and {len(titles) - len(shown)} more" if len(titles) > len(shown) else ""
    each = max(8, (room - len(more) - 2 * (len(shown) - 1)) // len(shown))
    return ", ".join(one_line(t, each) for t in shown) + more


def _autopilot_words(line: str, paused: list[str], failed: list[str]) -> str:
    """What the line says of Autopilot, within what a line holds. What could not be paused comes first: it runs."""
    parts = [(lead, titles) for lead, titles in ((" Could not pause: ", failed), (" Paused in Autopilot: ", paused))
             if titles]
    if not parts:
        return ""
    room = (MAX_LINE - len(line) - sum(len(lead) + 1 for lead, _ in parts)) // len(parts)
    return "".join(f"{lead}{_named(titles, room)}." for lead, titles in parts)
