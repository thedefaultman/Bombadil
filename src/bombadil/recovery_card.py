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

from . import paths, recovery

COMMAND = "bombadil-recovery-key"
DELAY = 5.0      # after the bar connects, so the welcome line is said first
TIMEOUT = 60     # systemd-cryptenroll asks the disk for a slot, which takes a few seconds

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
        self.up = {"type": "recovery_key", "key": str(data["key"]), "qr": list(data.get("qr") or []),
                   "again": again}
        await self._tell_bars(self.up)
        return True

    async def _fold(self) -> None:
        self.up = None
        await self._tell_bars({"type": "recovery_key", "key": None})

    async def _tell_bars(self, msg: dict) -> None:
        for writer in list(self.agentd.voice.bars):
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

    async def handle(self, t: str, writer) -> None:
        """The card's two buttons. Only a bar's press by the person counts."""
        if writer not in self.agentd.voice.bars or not await self.agentd._persons(writer):
            return
        async with self._lock:
            if self.up is None:
                return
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
                self.up = {"type": "recovery_key", "key": str(data["key"]), "qr": list(data.get("qr") or []),
                           "again": True}
                await self._tell_bars(self.up)
                return True, "New recovery key on the card. The old one no longer opens the disk."
            ok, data, why = await self._key("status")
            if not ok:
                return False, why or "The recovery key could not be read."
            if not data.get("encrypted"):
                return True, NOT_ENCRYPTED
            if not data.get("pending") or not await self._show(again=False):
                return True, ALREADY_SAVED
            self.later = False
            return True, "Your recovery key is on the card."


class Recovered:
    """The line after a start that went back (bombadil-boot writes what it undid to note.json). Said at every
    start until the person puts it away."""

    def __init__(self, agentd, note_path=None, seen_path=None):
        self.agentd = agentd
        self.note_path = note_path or recovery.Paths().note
        self.seen_path = seen_path or paths.state_dir() / "recovery-seen"
        self._notice: int | None = None
        self._id = ""

    def note(self) -> dict | None:
        """What the last way back undid, when the person has not yet put it away."""
        try:
            note = json.loads(self.note_path.read_text())
            ident = str(note["id"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        try:
            if self.seen_path.read_text().strip() == ident:
                return None
        except OSError:
            pass
        return note

    def say(self) -> None:
        note = self.note()
        if note is None:
            return
        line = recovery.note_line(note)
        self._id = str(note["id"])
        self._notice = self.agentd.notices.post("recovery", line, "ask", ttl=0, keep=True)
        undone = ", ".join(f"“{p}”" for p in note.get("undone") or [] if isinstance(p, str))
        said = f"at this start: {line}"
        if undone:
            said += f" Asks whose system changes were taken back: {undone}."
        if note.get("ok"):
            said += (" The system from before is kept; `sudo bombadil-rollback undone` puts it back at the next "
                     "restart. Do not do that unless asked, and say what broke before trying the same change again.")
        self.agentd._tell(said)

    def notice_ended(self, notice_id: int, room: bool) -> None:
        if notice_id != self._notice or room:
            return
        self._notice = None
        try:
            self.seen_path.parent.mkdir(parents=True, exist_ok=True)
            self.seen_path.write_text(self._id + "\n")
        except OSError as e:
            print(f"agentd: could not remember that the recovery line was read: {e}", file=sys.stderr)
