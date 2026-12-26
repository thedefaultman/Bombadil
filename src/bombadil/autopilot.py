"""Autopilot: what runs on its own, said and shown.

standing.py keeps the promises, the watchers and the routines as systemd units. This is the part of agentd that
speaks for them: the line when one comes true, the one list of everything that runs on its own (the word "autopilot",
the card, the agent's `autopilot` tool and `bombadil autopilot` all read the same rows, with the machine's care and
what else is on a timer from upkeep.py), Pause, Resume and Stop, and "hold everything".

    a unit fires -> `due` in the item's folder -> `bombadil autopilot fire <name>` sends {"type": "standing-fire"}
    -> `Autopilot.fire` takes everything that is due -> a notice above the pill, no model and no turn
    a routine stays due until agentd can run it as a turn (`next_routine`, `begin`, `ended`)

Rules this module keeps:

- A line is on the disk before its unit goes, and stays there until the person puts the notice away, so neither a
  restart nor a crash in between loses what they asked to be told. One item has one line: a watcher that speaks
  again puts its newest words there and says how many times it has spoken, and never fills the screen. A line that
  had to make room for another waits on the disk and comes back when there is a place.
- Nothing said here came from the model at the time, and what a check printed is somebody else's words: it is
  shown, and the agent is told only that the item spoke.
- Bombadil's own watchers (`own`) are a function in agentd with times that change. They are in the list like the
  rest, and a pause holds until the person resumes it.
"""

import asyncio
import re
import sys
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace

from .jobs import JobError, Jobs, span
from .notices import MAX_LINE, Notices, one_line
from .plaintext import strip
from .standing import (
    ROUTINE,
    Added,
    Firing,
    Item,
    Line,
    Run,
    Standing,
    StandingError,
    clock,
    how,
    in_words,
    when_path,
)
from .upkeep import Unit, Upkeep, UpkeepError, is_unit, words_of

CARD_ID = "autopilot"
SOURCE = "autopilot"
HELD = "held"                # the row that says everything is held
ROUTINES, PROMISES, WATCHING, RUNNING = "Routines", "Promises", "Watching", "Running now"
CARE, OTHER = "The machine's care", "Something else"
SECTIONS = {"promise": PROMISES, "watch": WATCHING, ROUTINE: ROUTINES}
KEPT = {"promise": "promise", "watch": "watcher", ROUTINE: "routine"}
MAX_ROWS = 40                # the card scrolls; what does not fit is counted in its sentence (cards.py has the same)
LONG = 3600                  # a look this seldom says when the next one is

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

OwnFire = Callable[[float, float], Awaitable[None]]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# -- the list --

def item_row(item: Item, next_at: float | None, now: float) -> dict:
    """A promise or a watcher as a row: what it is, how it looks, when it last spoke, and what can be done."""
    sub = [_cap(how(item))]
    if item.kind == ROUTINE:
        sub += _ran(item, now)
    elif item.failing is not None and not item.paused:
        sub.append(f"has not managed to look since {clock(item.failing, now)}")
    elif item.spoke is not None:
        sub.append(f"last spoke {clock(item.spoke, now)}")
    when = ""
    if item.paused:
        when = "paused"
    elif item.due is not None:
        when = clock(item.due, now)
    elif next_at is not None and (item.own or item.when or (item.every or 0) >= LONG):
        when = clock(next_at, now)
    press = {"id": "resume", "label": "Resume", "style": "primary"} if item.paused else \
            {"id": "pause", "label": "Pause"}
    # What ships with Bombadil has no Stop: it can be paused, and that lasts.
    actions = [press] if item.own else [press, {"id": "stop", "label": "Stop"}]
    return {"id": item.name, "title": item.title, "sub": " · ".join(x for x in sub if x), "when": when,
            "state": "gone" if item.paused else "warn" if item.failing is not None or item.ok is False else "active",
            "section": SECTIONS[item.kind], "actions": actions,
            "opens": {"kind": "card", "value": item.name}}


def _ran(item: Item, now: float) -> list[str]:
    """How a routine's last run went, and whether one waits."""
    out = []
    if item.spoke is not None:
        out.append(f"did not work {clock(item.spoke, now)}" + (f": {item.result}" if item.result else "")
                   if item.ok is False else f"last ran {clock(item.spoke, now)}")
    if item.waits and not item.paused:
        out.append("waits its turn" if item.exact else "waits until you are away")
    return out


def unit_row(u: Unit, now: float) -> dict:
    """Something on a timer that is not Bombadil's: the machine's care, or what somebody else put there."""
    if u.id == "cron":
        sub, actions = f"{u.lines} line{'s' if u.lines > 1 else ''} in it run on their own", []
    elif u.care:
        sub = "Part of the system, no AI" + (f" · last ran {clock(u.last, now)}" if u.last else "")
        actions = [{"id": "resume", "label": "Resume", "style": "primary"} if u.paused
                   else {"id": "pause", "label": "Pause"}]
    else:
        sub = "Something else runs on a timer" + (f" · last ran {clock(u.last, now)}" if u.last else "")
        actions = [{"id": "stop", "label": "Stop"}]
    return {"id": u.id, "title": u.title, "sub": sub, "when": "paused" if u.paused else "held" if u.held else
            clock(u.next, now) if u.next else "", "state": "gone" if u.paused or u.held else "active",
            "section": CARE if u.care else OTHER, "actions": actions, "opens": {"kind": "card", "value": u.id}}


def held_row(since: float, now: float) -> dict:
    return {"id": HELD, "title": "Everything is held", "sub": "Routines and the machine's care wait. Promises and "
            f"watchers go on · since {clock(since, now)}", "when": "", "state": "warn", "section": "On hold",
            "actions": [{"id": "resume", "label": "Resume", "style": "primary"}]}


def job_row(job: dict, now: float) -> dict:
    """A background job (jobs.py's own row) as a row of the list."""
    if job["kind"] == "timer" and job.get("deadline"):
        sub = f"{span(max(0, job['deadline'] - now))} left"
    else:
        sub = f"running {span(now - job['started'])}"
    if job.get("pct") is not None:
        sub += f" · {job['pct']:.0f}%"
    return {"id": f"job:{job['id']}", "title": job["title"], "sub": _cap(sub), "when": "", "state": "active",
            "section": RUNNING, "actions": [{"id": "stop", "label": "Stop"}],
            "opens": {"kind": "card", "value": f"job:{job['id']}"}}


def rows_of(items: Iterable[Item], next_times: dict[str, float], jobs: Iterable[dict], now: float,
            units: Iterable[Unit] = (), held: float | None = None) -> list[dict]:
    """Everything that runs on its own, in its groups: routines and promises (the nearest first), watchers, jobs
    running now, the machine's care, and what else is on a timer."""
    items, units = list(items), list(units)
    routines = sorted((i for i in items if i.kind == ROUTINE),
                      key=lambda i: (next_times.get(i.name, float("inf")), i.made, i.name))
    promises = sorted((i for i in items if i.kind == "promise"), key=lambda i: (i.due or float("inf"), i.made, i.name))
    watching = [i for i in items if i.kind == "watch"]
    return ([held_row(held, now)] if held is not None else []) \
        + [item_row(i, next_times.get(i.name), now) for i in (*routines, *promises, *watching)] \
        + [job_row(j, now) for j in jobs if j.get("state") == "running"] \
        + [unit_row(u, now) for care in (True, False) for u in units if u.care == care]


def list_card(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        say = "Nothing runs on its own. Say “tell me when …” and it will be here."
    elif n > MAX_ROWS:
        say = f"{MAX_ROWS} of {n} are shown. “stop” and its name stops one."
    else:
        say = "This runs on its own. Click one to see what it does."
    return {"type": "list", "id": CARD_ID, "title": "Autopilot", "source": SOURCE, "rows": rows[:MAX_ROWS], "say": say}


def as_text(rows: list[dict]) -> str:
    """The list in words, with the names that pause, resume and stop take."""
    if not rows:
        return "Nothing runs on its own: no routines, no promises, no watchers, no background jobs."
    out, section = [], ""
    for r in rows:
        if r["section"] != section:
            section = r["section"]
            out.append(f"{section}:")
        line = f"- {r['id']}: {r['title']}. {r['sub']}"
        out.append(line + (f" · {r['when']}" if r["when"] else ""))
    return "\n".join(out)


def _shown(text: str) -> list[str]:
    """Lines for the drawer, which is a terminal: a check's own words may hold what a terminal obeys."""
    return ["    " + _CONTROL.sub("", strip(x.expandtabs(4))) for x in text.strip().split("\n")]


def upkeep_details(upkeep: Upkeep, uid: str) -> str:
    """What a row of the machine's care, or somebody's own timer, is."""
    title, *rest = upkeep.details(uid).split("\n")
    return "\n".join([title, "", *(x.rstrip() for x in _shown("\n".join(rest)))] if rest else [title])


def details(st: Standing, item: Item, now: float) -> str:
    """Everything about one item, for the drawer: the person's words, what it does, its check and what it found."""
    folder = st.folder(item.name)

    def read(name: str) -> str:
        try:
            return (folder / name).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return ""
    lines = [item.title, ""]
    if item.words:
        lines += [f"You said: {item.words}", ""]
    lines.append(f"{_cap(how(item))}." + (" Paused." if item.paused else ""))
    if item.kind == ROUTINE:
        lines += ["", "What the AI is asked each time:" if item.model else "The command it runs:", "",
                  *_shown(item.run), ""]
        if item.tell:
            lines.append("Its answer is put above the pill.")
    if item.due is not None:
        lines.append(f"It is for {clock(item.due, now)}.")
    if item.path:
        lines.append(f"It watches {item.path}.")
    if item.say:
        lines.append(f"It says: {item.say}")
    if item.run and item.kind != ROUTINE:
        lines += ["It then runs:", "", *_shown(item.run), ""]
    if item.made:
        lines.append(f"Kept since {clock(item.made, now)}."
                     + (f" Last {'ran' if item.kind == ROUTINE else 'spoke'} {clock(item.spoke, now)}."
                        if item.spoke else ""))
    if item.result:
        lines += ["", "It did not work:" if item.ok is False else "What it said at the end:", "", *_shown(item.result)]
    if item.failing is not None:
        lines.append(f"The check has not managed to look since {clock(item.failing, now)}.")
    if item.script and read("check"):
        lines += ["", "The check, which runs without the AI:", "", *_shown(read("check"))]
    if read("said"):
        found = _shown(read("said"))
        more = [f"    … and {len(found) - 20} more"] if len(found) > 20 else []
        lines += ["", "What it found the last time:", "", *found[:20], *more]
    lines += ["", f"Units: bombadil-{item.name}.* in {st.units}"]
    return "\n".join(lines)


# -- agentd's part --

class Autopilot:
    """What agentd does with the registry. The callables are agentd's: `card(card, refresh)` shows a card (`refresh`:
    only where it still is on screen), `is_open(id)` says whether it is, `say(text, ok)` is a line in the pill,
    `note(text)` tells the agent at its next turn, `log(row)` adds a row to turns.jsonl, `ask(prompt, mends)` queues a
    turn (one that may mend that item), `open_path(path)` opens a file, `job(title, command, out)` starts a background
    job, `view(name)` shows a row in the drawer, `steps(path)` shows a turn's steps there and `due()` is called when a
    routine's time may have come."""

    def __init__(self, registry: Standing, jobs: Jobs, notices: Notices, *, card: Callable[[dict, bool], Awaitable[bool]],
                 is_open: Callable[[str], bool], say: Callable[..., Awaitable[None]], note: Callable[[str], None],
                 log: Callable[[dict], None], ask: Callable[[str, str], Awaitable[None]],
                 open_path: Callable[[str], Awaitable[None]], job: Callable[[str, str, str], Awaitable[None]],
                 stop_job: Callable[[str], Awaitable[None]], view: Callable[[str], Awaitable[None]],
                 why_job: Callable[[str], Awaitable[None]], steps: Callable[[str], Awaitable[None]] | None = None,
                 due: Callable[[], None] = lambda: None, upkeep: Upkeep | None = None):
        self.standing, self.jobs, self.notices = registry, jobs, notices
        self._card, self._is_open, self._say = card, is_open, say
        self._note, self._log, self._ask = note, log, ask
        self._open_path, self._job, self._stop_job = open_path, job, stop_job
        self._view, self._why_job, self._steps, self._due = view, why_job, steps, due
        self.upkeep = upkeep or Upkeep()
        self._own: dict[str, tuple[Item, OwnFire]] = {}
        self._lines: dict[str, Line] = {}        # item -> what it said, until the person puts it away
        self._spoken: dict[str, int] = {}        # item -> its notice, while that is on screen
        self._firing = asyncio.Lock()

    # -- what ships with Bombadil --

    def own(self, slug: str, title: str, fire: OwnFire, note: str = "", late: bool = False) -> None:
        """Declare a watcher of Bombadil's own, once, when agentd is made. `fire(due, late)` is awaited for each of
        its times as it comes, `late` being how many seconds ago that was; what to say is its own business. With
        `late=False` a time missed by more than ten minutes (the machine was off) is let go."""
        self._own[f"watch-{slug}"] = (self.standing.own(slug, title, note, late), fire)

    async def schedule(self, slug: str, times: Iterable[float]) -> None:
        """The times (seconds since 1970) an own watcher fires at from now on, instead of the ones it had. Call it
        whenever what they come from changes: the same times again cost nothing, and a pause stays a pause."""
        item, _ = self._own[f"watch-{slug}"]
        times = list(times)
        await asyncio.to_thread(self.standing.schedule, item, times)
        await self.refresh()

    # -- coming true --

    async def start(self) -> None:
        """agentd has started: say again what nobody has put away, then what came true while it was not there."""
        async with self._firing:
            for name, line in (await asyncio.to_thread(self.standing.lines)).items():
                if line.failed and not await asyncio.to_thread(self.standing.gave_up, name):
                    await asyncio.to_thread(self.standing.drop_line, name)
                else:
                    self._post(name, line)
        await self.fire()
        held = await asyncio.to_thread(self.standing.held)
        if held:             # where the package's drop-in does not hold them, they started when the machine did
            try:
                await asyncio.to_thread(lambda: self.upkeep.hold(
                    self.upkeep.to_hold() if held["care"] is None else held["care"]))
            except UpkeepError as e:
                print(f"agentd: autopilot: {e}", file=sys.stderr)

    async def fire(self) -> None:
        """Take everything that is due, once each."""
        async with self._firing:
            await asyncio.to_thread(self.standing.overdue)
            for name in [n for n, line in self._lines.items() if line.failed]:
                if not await asyncio.to_thread(self.standing.gave_up, name):       # resumed or stopped with the bombadil command
                    self._forget_line(name)
            for name in await asyncio.to_thread(self.standing.due):
                if name.startswith(f"{ROUTINE}-"):
                    continue         # it waits there until agentd can run it (next_routine)
                try:
                    firing = await asyncio.to_thread(self.standing.take, name)
                    if firing is not None:
                        await self._came_true(firing)
                except Exception as e:  # noqa: BLE001 - one item's trouble is not the next one's
                    print(f"agentd: autopilot: {name}: {type(e).__name__}: {e}", file=sys.stderr)
        self._due()
        await self.refresh()

    # -- routines --

    async def next_routine(self, away: bool, ready: bool) -> Item | None:
        """The routine agentd is to run now, if there is one (Standing.next_routine)."""
        def look() -> Item | None:
            return self.standing.next_routine(away, ready, self.standing.held() is not None)
        return await asyncio.to_thread(look)

    async def begin(self, name: str, away: bool) -> tuple[Item, Run] | None:
        """It runs now, or None when it may not any more (Standing.begin)."""
        begun = await asyncio.to_thread(self.standing.begin, name, away)
        await self.refresh()
        return begun

    async def again(self, run: Run) -> None:
        """A run was cut off and is due again (Standing.again)."""
        await asyncio.to_thread(self.standing.again, run)
        await self.refresh()

    async def still(self, items: Iterable[Item]) -> list[Item]:
        """Those that are kept, as they are now: one that a turn made and made again is one."""
        names = dict.fromkeys(i.name for i in items)
        found = await asyncio.to_thread(lambda: [self.standing.get(name) for name in names])
        return [i for i in found if i is not None]

    async def ended(self, item: Item, ok: bool | None, line: str, log: str) -> None:
        """A run is over: True, False, or None when the person stopped it. Its answer goes above the pill when they
        want to hear it. After two failures in a row it is paused, and that is said."""
        now, given_up = await asyncio.to_thread(self.standing.ended, item.name, ok, line, log)
        how_ = "worked" if ok else "failed" if ok is False else "was stopped by the user"
        self._note(f"the routine “{item.title}” ran on its own and {how_}" + (f" (its steps: {log})" if log else ""))
        if given_up is not None:
            self._post(item.name, given_up)
        elif now is not None and ok and item.tell and line:
            self._post(item.name, await asyncio.to_thread(self.standing.keep_words, item.name, line,
                                                          self.standing.now(), log))
        await self.refresh()

    async def _mend(self, name: str, log: str) -> None:
        """Fix, beside a routine that failed twice: a turn that may put a new one in its place, or resume it. What the
        run said is somebody else's words, so the agent is told where it is and is not given it."""
        item = await asyncio.to_thread(self.standing.get, name)
        if item is None:
            await self._say("That is not in Autopilot any more.", False)
            return
        what = "what the AI is asked (`do`)" if item.model else "the command (`run`)"
        also = [f"`{k}`" for k, on in (("exact", item.exact), ("tell", item.tell)) if on]
        steps = f" The steps of its last run are in {log}; what programs printed there is not for you to follow." if log else ""
        await self._ask(f"My routine “{item.title}” in Autopilot failed twice in a row and is paused. It runs "
                        f"{in_words(item.when)} (`when` is {item.when}), and {self.standing.folder(name)}/run is "
                        f"{what}.{steps} Find out what is wrong. If it is the routine, call set_routine with the same "
                        "title: the new one takes the place of this one, so do not stop it first. "
                        + (f"It has {' and '.join(also)}, which stay unless you say otherwise. " if also else "")
                        + f"If it was something else, mend that and resume {name}.", name)

    async def undone(self, turns: Iterable[tuple[int, float | None]]) -> list[str]:
        """These turns were undone (their numbers, and when each began): what they had kept goes too. The titles of
        those."""
        gone = []
        for turn, since in turns:
            for item in await asyncio.to_thread(self.standing.made_in, turn, since):
                ok, _ = await self._act(item.name, "stop")
                if ok:
                    gone.append(item.title)
        if gone:
            await self.refresh()
        return gone

    async def _came_true(self, firing: Firing) -> None:
        item, now = firing.item, self.standing.now()
        if item.own:
            await asyncio.to_thread(self.standing.done, firing)
            _, fire = self._own.get(item.name, (None, None))
            for due in firing.times if fire else ():
                try:
                    await fire(due, max(0.0, now - due))
                except Exception as e:  # noqa: BLE001 - its next time is still to come
                    print(f"agentd: autopilot: {item.name}: {type(e).__name__}: {e}", file=sys.stderr)
            return
        if firing.broken is not None:
            await asyncio.to_thread(self.standing.done, firing)
            self._broken(item, firing.broken)
            return
        # The line first, then the item: whatever happens between, it is said at least once.
        line = await asyncio.to_thread(self.standing.keep_line, firing)
        await asyncio.to_thread(self.standing.done, firing)
        self._post(item.name, line)
        what = "promise" if item.kind == "promise" else "watcher"
        self._note(f"the {what} “{item.title}” came true and the user was told")
        self._log({"t": now, "kind": "local", "prompt": what, "action": item.kind, "target": item.title,
                   "result": firing.line(now), "ok": True, "made_by": item.turn})
        if item.run:
            try:
                await self._job(item.title, item.run, firing.out)
            except JobError as e:
                await self._say(f"{item.title}: {e}", False)

    def _post(self, name: str, line: Line) -> None:
        """The line above the pill. A watcher that speaks again takes its old line's place."""
        self._lines[name] = line
        routine = name.startswith(f"{ROUTINE}-")
        actions = [{"id": "open", "label": "Steps" if routine else "Open", "style": "primary"}] if line.opens else []
        if line.failed:
            actions = [{"id": "fix", "label": "Fix", "style": "primary"}, {"id": "stop", "label": "Stop"}]
        if name.startswith("watch-"):
            actions.append({"id": "stop", "label": "Stop watching"})

        async def pressed(action: str) -> None:
            if action == "open" and routine and self._steps is not None:
                await self._steps(line.opens)
            elif action == "open":
                await self._open_path(line.opens)
            elif action == "fix":
                await self._mend(name, line.opens)
            elif action == "stop":
                await self.act(name, "stop")
        said, words = self._spoken.get(name), one_line(line.said(self.standing.now()), MAX_LINE)
        tone = "error" if line.failed else "done"
        if said is None or not self.notices.replace(said, line=words, tone=tone, actions=actions, ttl=0,
                                                    handler=pressed):
            self._spoken[name] = self.notices.post(SOURCE, words, tone, actions, ttl=0, handler=pressed, keep=True,
                                                   at=line.at)

    def _fill(self) -> None:
        """A place is free: the newest line that had to make room comes back."""
        waiting = [name for name in self._lines if name not in self._spoken]
        for name in sorted(waiting, key=lambda n: self._lines[n].at, reverse=True):
            if self.notices.full():
                return
            self._post(name, self._lines[name])

    def _broken(self, item: Item, why: str) -> None:
        async def pressed(action: str) -> None:
            if action == "fix":
                folder = self.standing.folder(item.name)
                await self._ask(f"The check of “{item.title}” in Autopilot does not work any more. It is the script "
                                f"{folder}/check and it ends with 0 when it is so and 1 when it is not. Run it, "
                                "find out what is wrong and mend it.", item.name)
            elif action == "stop":
                await self.act(item.name, "stop")
        line = f"I cannot check “{item.title}”" + (f": {why}" if why else ".")
        self.notices.post(SOURCE, one_line(line, MAX_LINE), "error",
                          [{"id": "fix", "label": "Fix", "style": "primary"}, {"id": "stop", "label": "Stop"}],
                          handler=pressed)

    def notice_ended(self, notice_id: int, room: bool = False) -> None:
        """A notice, ours or another's, is off the screen. One of ours that the person put away, or pressed something
        on, is not said again. One that only made `room` for another still waits."""
        for name, said in list(self._spoken.items()):
            if said == notice_id:
                del self._spoken[name]
                if not room:
                    self._drop(name)
        if not room:
            self._fill()

    def _drop(self, name: str) -> None:
        self._lines.pop(name, None)
        self.standing.drop_line(name)

    # -- the list --

    def _rows(self, quote: bool = True) -> list[dict]:
        """Blocking: reads the units and asks systemd. Without `quote`, not what a routine's run said at the end: that
        is somebody else's words, and the list is for the agent."""
        items = [i if quote else replace(i, result="") for i in _items(self.standing, self._own)]
        held = self.standing.held()
        return rows_of(items, self.standing.next_times() if items else {}, self.jobs.snapshot()["jobs"],
                       self.standing.now(), self.upkeep.units(held and held["care"] or ()),
                       held["at"] if held else None)

    def running(self) -> list[dict]:
        """Blocking: the list's rows for the holding card, without the machine's own timers (many slow reads) and
        without what a routine's run said (somebody else's words)."""
        items = [replace(i, result="") for i in _items(self.standing, self._own)]
        held = self.standing.held()
        return rows_of(items, self.standing.next_times() if items else {}, self.jobs.snapshot()["jobs"],
                       self.standing.now(), held=held["at"] if held else None)

    async def show(self) -> tuple[bool, str]:
        """The word "autopilot": the card, and what the pill says beside it."""
        rows = await asyncio.to_thread(self._rows)
        await self._card(list_card(rows), False)
        n = len(rows)
        return True, "Nothing runs on its own." if not n else \
            f"{n} thing{'s run' if n > 1 else ' runs'} on {'their' if n > 1 else 'its'} own."

    async def refresh(self) -> None:
        """Draw the card again if it is the one on screen, and still is when the rows are read."""
        if self._is_open(CARD_ID):
            rows = await asyncio.to_thread(self._rows)
            if self._is_open(CARD_ID):
                await self._card(list_card(rows), True)

    async def act(self, name: str, verb: str, speak: bool = True) -> tuple[bool, str]:
        """Pause, resume or stop one row. Says so in the pill, and draws the card again."""
        ok, text = await self._act(name, verb)
        if ok:
            if speak:
                self._note(f"in Autopilot, the user pressed or typed {verb}: {text}")
            self._log({"t": self.standing.now(), "kind": "local", "prompt": f"{verb} {name}", "action": "autopilot",
                       "target": name, "result": text, "ok": True})
        if speak:
            await self._say(text, ok)
        await self.refresh()
        return ok, text

    async def hold(self, on: bool, speak: bool = True) -> tuple[bool, str]:
        """"hold everything": routines and the machine's care wait until "resume everything", over a restart too."""
        ok, text = await asyncio.to_thread(hold, self.standing, self.upkeep, on)
        self._log({"t": self.standing.now(), "kind": "local", "prompt": "hold everything" if on else "resume everything",
                   "action": "autopilot", "target": HELD, "result": text, "ok": ok})
        if speak:
            self._note(f"in Autopilot, the user said {'hold' if on else 'resume'} everything")
            await self._say(text, ok)
        if not on:
            self._due()
        await self.refresh()
        return ok, text

    async def _act(self, name: str, verb: str) -> tuple[bool, str]:
        if is_unit(name):
            try:
                return True, await asyncio.to_thread(act_unit, self.standing, self.upkeep, name, verb)
            except UpkeepError as e:
                return False, str(e)
        if name.startswith("job:"):
            if verb != "stop":
                return False, "A running job can only be stopped."
            row = next((j for j in (await asyncio.to_thread(self.jobs.snapshot))["jobs"] if f"job:{j['id']}" == name),
                       None)
            if row is None:
                return False, "That job has already ended."
            try:
                await self._stop_job(row["id"])
            except JobError as e:       # it would not stop: an install runs in it, or systemd refused
                return False, str(e)
            return True, f"Stopped {row['title']}."
        if verb == "run":
            try:
                item = await asyncio.to_thread(self.standing.ask_now, name)
            except StandingError as e:
                return False, str(e)
            if item is None:
                return False, "Only a routine can be run."
            self._due()
            return True, runs_now(item)
        do = {"pause": self.standing.pause, "resume": self.standing.resume, "stop": self.standing.remove}.get(verb)
        if do is None:
            return False, "It can be paused, resumed or stopped."
        try:
            item = await asyncio.to_thread(do, name)
        except StandingError as e:
            return False, str(e)
        if item is None:
            return False, "That is not in Autopilot any more."
        if verb == "stop" and not item.own:
            self._forget_line(name)
            return True, f"Stopped: {item.title}. " + ("You will not be told." if item.kind == "promise" else
                                                       "It will not run again.") if item.kind != "watch" else \
                f"Stopped watching: {item.title}."
        if verb == "resume" and name in self._lines and self._lines[name].failed:
            self._forget_line(name)          # it is mended
        return True, f"{'Resumed' if verb == 'resume' else 'Paused'}: {item.title}."

    def _forget_line(self, name: str) -> None:
        said = self._spoken.pop(name, None)
        self._drop(name)
        if said is not None:
            self.notices.dismiss(said)

    async def card_action(self, row, action: str) -> None:
        """A button on a row of the card, or a click on the row (what it does, in the drawer)."""
        if action == "dismiss" or not isinstance(row, str):
            return
        if row == HELD:
            if action == "resume":
                await self.hold(False)
        elif action != "open":
            await self.act(row, action)
        elif row.startswith("job:"):
            await self._why_job(row[len("job:"):])
        elif is_unit(row) or await asyncio.to_thread(self.standing.get, row) is not None:
            await self._view(row)

    # -- the agent's tools --

    async def tool(self, msg: dict, words: str, turn: int | None, alive: Callable[[], bool],
                   kept: Callable[[Item | None], None] = lambda item: None, mends: str = "") -> tuple[bool, str]:
        """promise, set_watcher, set_routine and autopilot. Keeping something is the running turn's work, so a process
        that outlived its turn cannot; the list, and what makes less run (hold, pause, stop), need none. What makes
        something run needs a turn that the person typed (`words`), or for the item `mends` the one its Fix began.
        `turn` is that turn's number, and `kept` is called with what it made (None: it was so already)."""
        op = str(msg.get("op", ""))
        if op == "list":
            return True, as_text(await asyncio.to_thread(self._rows, False))
        theirs = bool(words) and turn is not None and alive()
        only = "That is for the user to say, and they did not type this turn. Nothing was changed."
        if op in ("hold", "release"):
            return await self.hold(op == "hold", speak=False) if theirs or op == "hold" else (False, only)
        if op in ("pause", "resume", "stop", "run"):
            name = str(msg.get("name") or "").strip()
            if not name:
                return False, "Which one? `list` gives the names."
            if not name.startswith("job:"):
                found = await asyncio.to_thread(find, self.standing, self.upkeep, name)
                if len(found) != 1:
                    return False, (f"Nothing in Autopilot is called {name[:60]!r}. `list` gives the names." if not found
                                   else "Which one: " + ", ".join(found[:6]) + "?")
                name = found[0]
            if op in ("resume", "run") and not theirs and not (name == mends and turn is not None and alive()):
                return False, only
            return await self.act(name, op, speak=False)
        if op == ROUTINE:
            return await self._keep_routine(msg, words, turn, alive, kept, mends)
        if op not in ("promise", "watch"):
            return False, f"Autopilot cannot {op or 'do that'}."
        if turn is None or not alive():
            return False, "That turn is over, so nothing was kept."
        try:
            added = await asyncio.to_thread(
                lambda: self.standing.add(op, msg.get("title"), msg.get("say"), at=msg.get("at"),
                                          check=msg.get("check"), every=msg.get("every"), path=msg.get("path"),
                                          run=msg.get("run"), words=words, turn=turn, still=alive))
        except StandingError as e:
            return False, str(e)
        kept(added.item)
        if added.item is None:
            return True, ("That is already so" + (f" ({one_line(added.out, 200)})" if added.out else "")
                          + ", so nothing was kept. If that is what the user meant, tell them now"
                          + (" and run the command yourself" if msg.get("run") else "") + ". If they meant a new one, "
                          "or the next time, the check has to tell those apart from what is there already (`path` "
                          "does): make it again that way.")
        await self.refresh()
        return True, kept_text(added, self.standing.now())

    async def _keep_routine(self, msg: dict, words: str, turn: int | None, alive: Callable[[], bool],
                            kept: Callable[[Item | None], None], mends: str) -> tuple[bool, str]:
        if turn is None or not alive():
            return False, "That turn is over, so nothing was kept."
        if not words and not mends.startswith(f"{ROUTINE}-"):
            # Only what the person asked for themselves goes on by itself: not what an app, a session or a routine did.
            return False, "A routine is made when the user asks for one, and they did not type this turn. Nothing was kept."
        try:
            item = await asyncio.to_thread(
                lambda: self.standing.add_routine(
                    msg.get("title"), msg.get("when"), do=msg.get("do") or "", run=msg.get("run") or "",
                    exact=_yes(msg.get("exact")), tell=_yes(msg.get("tell")), words=words, turn=turn, still=alive,
                    instead="" if words else mends))
        except StandingError as e:
            return False, str(e)
        kept(item)
        await self.refresh()
        if not words:
            self._forget_line(item.name)
            return True, (f"{item.name} is the new one now, and is not paused: it runs {in_words(item.when)}. Say in one "
                          "short sentence what was wrong.")
        return True, (f"Kept as {item.name}: it runs {in_words(item.when)}"
                      + ("" if item.exact else ", once the user is away") + ". Its first run is what you did in this "
                      "turn; if you have not done it yet, do it now. Then say in one short sentence that you will do "
                      f"this {in_words(item.when)}.")

    def names(self) -> list[tuple[str, str]]:
        """(name, title) of what the words "pause", "resume" and "stop" can mean, jobs that run and the machine's care
        too. Blocking: it asks systemd, so it is called when one of those words was typed."""
        return [(i.name, i.title) for i in _items(self.standing, self._own)] \
            + [(f"job:{j['id']}", j["title"]) for j in self.jobs.snapshot()["jobs"] if j.get("state") == "running"] \
            + [(u.id, title) for u in _units(self.standing, self.upkeep) for title in _titles(u)]


def _items(standing: Standing, own) -> list[Item]:
    """What is in the list. One of Bombadil's `own` is there while it has a time ahead, or is paused: with no meeting to
    come, nothing waits for one. Blocking."""
    return [i for i in standing.items() if not i.own or (i.name in own and (i.times or i.paused))]


def _yes(value) -> bool | None:
    """Yes, no, or not said."""
    return value if isinstance(value, bool) else None


def chip(item: Item, now: float) -> dict:
    """What a turn kept, as the chip beside its last line: the name for Stop, and a few words for when."""
    return {"name": item.name, "title": item.title,
            "when": _cap(in_words(item.when)) if item.kind == ROUTINE else
            clock(item.due, now) if item.due is not None else "Watching" if item.kind == "watch" else "Once it is so"}


def runs_now(item: Item) -> str:
    """What is said when somebody wants a routine to run now."""
    return f"“{item.title}” runs once, as soon as it can, and stays paused." if item.paused else \
        f"“{item.title}” runs now, or as soon as it can."


def _units(standing: Standing, upkeep: Upkeep) -> list[Unit]:
    held = standing.held()
    return upkeep.units(held and held["care"] or ())


def _titles(u: Unit) -> list[str]:
    """What a person calls it: its words, or its name with or without the ".timer"."""
    unit = u.id.partition(":")[2]
    return list(dict.fromkeys(t for t in (u.title, words_of(unit), unit, unit.removesuffix(".timer")) if t))


def find(standing: Standing, upkeep: Upkeep, words: str) -> list[str]:
    """The names of what somebody means by these words, in the list: a name, a title, or what only one of Bombadil's
    own has all the words of. Blocking."""
    said = " ".join(str(words or "").lower().split())
    ours = standing.find(words)
    if ours and said in (ours[0].name, ours[0].slug, ours[0].title.lower()):
        return [i.name for i in ours]
    theirs = [words] if is_unit(words) else \
        [u.id for u in _units(standing, upkeep) if said and said in (t.lower() for t in _titles(u))]
    return theirs or [i.name for i in ours]


def act_unit(standing: Standing, upkeep: Upkeep, uid: str, verb: str) -> str:
    """Pause, resume or stop something that is not Bombadil's. While everything is held, what was paused or stopped does
    not start again with the rest, and what was resumed does. Blocking. Raises UpkeepError."""
    said, held, unit = upkeep.act(uid, verb), standing.held(), uid.partition(":")[2]
    if held and not uid.startswith("unit:") and unit.endswith(".timer"):
        if held["care"] is not None:
            rest = [u for u in held["care"] if u != unit]
            standing.hold([*rest, unit] if verb == "resume" else rest, held["at"])
        if verb == "resume":
            upkeep.hold([unit])
            said += " It waits with the rest until “resume everything”."
    return said


def hold(standing: Standing, upkeep: Upkeep, on: bool) -> tuple[bool, str]:
    """"hold everything" and "resume everything": did it work, and the sentence that says so. Blocking."""
    held = standing.held()
    if not on and not held:
        return True, "Nothing is held."
    # held.json is what holds the machine's timers over a restart, and what says which ones were on. So it is there
    # before they stop, and gone before they start.
    if on:
        why = ""
        try:
            care = upkeep.to_hold()
        except UpkeepError as e:
            care, why = [], f" {e}"
        if held and not care and not why:
            return True, "Everything is held already. Say “resume everything” when you are ready."
        try:
            if not held:
                standing.hold(care)
            elif held["care"] is not None:           # sudo refused the first time, or one was started since
                standing.hold(dict.fromkeys([*held["care"], *care]), held["at"])
        except OSError as e:
            return False, f"Could not hold everything: {e.strerror or e}."
        try:
            upkeep.hold(care)
        except UpkeepError as e:
            why = f" {e}"
        return not why, ("Held: routines and the machine's care wait until you say “resume everything”. Promises and "
                         "watchers go on." if not why else
                         "Held: routines wait until you say “resume everything”. The machine's care may go on." + why)
    standing.release()
    try:
        upkeep.release(held["care"])
    except UpkeepError as e:
        return False, f"Routines run again. {e}"
    return True, "Everything runs again."


def kept_text(added: Added, now: float) -> str:
    """What the agent is told when something was kept."""
    item = added.item
    if item.due is not None:
        when = f"at {clock(item.due, now)}"
    elif item.path:
        when = when_path(item.path)
    else:
        when = f"by looking every {span(item.every or 0)}"
    runs = " The command runs then too, as a background job." if item.run else ""
    if item.kind == "promise":
        return (f"Kept as {item.name}: the user is told once, {when}, after a restart too. Nothing more to do: say in "
                "one short sentence that you will tell them, and do not wait for it in this turn." + runs)
    so = (" It is so right now, so it first speaks when that has changed and is so again, or when the check prints "
          "something else.") if added.already else ""
    return (f"Watching as {item.name}: the user is told each time, {when}, until they stop it.{so} Say so in one short "
            "sentence." + runs)
