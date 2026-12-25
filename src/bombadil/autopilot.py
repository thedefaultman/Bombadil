"""Autopilot: what runs on its own, said and shown.

standing.py keeps the promises and the watchers as systemd units. This is the part of agentd that speaks for
them: the line when one comes true, the one list of everything that runs on its own (the word "autopilot", the
card, the agent's `autopilot` tool and `bombadil autopilot` all read the same rows), and Pause, Resume and Stop.

    a unit fires -> `bombadil autopilot fire <name>` leaves `due` in the item's folder -> {"type": "standing-fire"}
    -> `Autopilot.fire` takes everything that is due -> a notice above the pill, no model and no turn

Rules this module keeps:

- A line is on the disk before its unit goes, and stays there until the person puts the notice away, so neither a
  restart nor a crash in between loses what they asked to be told. One item has one line: a watcher that speaks
  again replaces what it said, and never fills the screen.
- Nothing said here came from the model at the time, and what a check printed is somebody else's words: it is
  shown, and the agent is told only that the item spoke.
- Bombadil's own watchers (`own`) are a function in agentd with times that change. They are in the list like the
  rest, and a pause holds until the person resumes it.
"""

import asyncio
import shlex
import sys
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path

from .jobs import JobError, Jobs, span
from .notices import MAX_LINE, Notices, one_line
from .standing import Added, Firing, Item, Standing, StandingError, clock, how

CARD_ID = "autopilot"
SOURCE = "autopilot"
PROMISES, WATCHING, RUNNING = "Promises", "Watching", "Running now"
MAX_ROWS = 40                # the card scrolls; what does not fit is counted in its sentence (cards.py has the same)
LONG = 3600                  # a look this seldom says when the next one is

OwnFire = Callable[[float, float], Awaitable[None]]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# -- the list --

def item_row(item: Item, next_at: float | None, now: float) -> dict:
    """A promise or a watcher as a row: what it is, how it looks, when it last spoke, and what can be done."""
    sub = [_cap(how(item))]
    if item.failing is not None and not item.paused:
        sub.append(f"has not managed to look since {clock(item.failing, now)}")
    elif item.spoke is not None:
        sub.append(f"last spoke {clock(item.spoke, now)}")
    when = ""
    if item.paused:
        when = "paused"
    elif item.due is not None:
        when = clock(item.due, now)
    elif next_at is not None and (item.own or (item.every or 0) >= LONG):
        when = clock(next_at, now)
    press = {"id": "resume", "label": "Resume", "style": "primary"} if item.paused else \
            {"id": "pause", "label": "Pause"}
    # What ships with Bombadil has no Stop: it can be paused, and that lasts.
    actions = [press] if item.own else [press, {"id": "stop", "label": "Stop"}]
    return {"id": item.name, "title": item.title, "sub": " · ".join(x for x in sub if x), "when": when,
            "state": "gone" if item.paused else "warn" if item.failing is not None else "active",
            "section": PROMISES if item.kind == "promise" else WATCHING, "actions": actions,
            "opens": {"kind": "card", "value": item.name}}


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


def rows_of(items: Iterable[Item], next_times: dict[str, float], jobs: Iterable[dict], now: float) -> list[dict]:
    """Everything that runs on its own, in its groups: promises (the nearest first), watchers, jobs running now."""
    items = list(items)
    promises = sorted((i for i in items if i.kind == "promise"), key=lambda i: (i.due or float("inf"), i.made, i.name))
    watching = [i for i in items if i.kind == "watch"]
    return [item_row(i, next_times.get(i.name), now) for i in (*promises, *watching)] \
        + [job_row(j, now) for j in jobs if j.get("state") == "running"]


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
        return "Nothing runs on its own: no promises, no watchers, no background jobs."
    out, section = [], ""
    for r in rows:
        if r["section"] != section:
            section = r["section"]
            out.append(f"{section}:")
        line = f"- {r['id']}: {r['title']}. {r['sub']}"
        out.append(line + (f" · {r['when']}" if r["when"] else ""))
    return "\n".join(out)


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
    if item.due is not None:
        lines.append(f"It is for {clock(item.due, now)}.")
    if item.path:
        lines.append(f"It watches {item.path}.")
    if item.say:
        lines.append(f"It says: {item.say}")
    if item.run or read("run"):
        lines += ["It then runs:", "", *("    " + x for x in (item.run or read("run")).splitlines())]
    if item.made:
        lines.append(f"Kept since {clock(item.made, now)}."
                     + (f" Last spoke {clock(item.spoke, now)}." if item.spoke else ""))
    if item.failing is not None:
        lines.append(f"The check has not managed to look since {clock(item.failing, now)}.")
    if item.script and read("check"):
        lines += ["", "The check, which runs without the AI:", "", *("    " + x for x in read("check").splitlines())]
    if read("said"):
        lines += ["", "What it found the last time:", "", *("    " + x for x in read("said").splitlines()[:20])]
    lines += ["", f"Units: bombadil-{item.name}.* in {st.units}"]
    return "\n".join(lines)


# -- agentd's part --

class Autopilot:
    """What agentd does with the registry. The callables are agentd's: `card(card)` shows a card, `is_open(id)` says
    whether it is on screen, `say(text, ok)` is a line in the pill, `note(text)` tells the agent at its next turn,
    `log(row)` adds a row to turns.jsonl, `ask(prompt)` queues a turn, `open_path(path)` opens a file,
    `job(title, command)` starts a background job and `view(argv)` shows a command in the drawer."""

    def __init__(self, registry: Standing, jobs: Jobs, notices: Notices, *, card: Callable[[dict], Awaitable[bool]],
                 is_open: Callable[[str], bool], say: Callable[..., Awaitable[None]], note: Callable[[str], None],
                 log: Callable[[dict], None], ask: Callable[[str], Awaitable[None]],
                 open_path: Callable[[str], Awaitable[None]], job: Callable[[str, str], Awaitable[None]],
                 stop_job: Callable[[str], Awaitable[None]], view: Callable[[Item], Awaitable[None]],
                 why_job: Callable[[str], Awaitable[None]]):
        self.standing, self.jobs, self.notices = registry, jobs, notices
        self._card, self._is_open, self._say = card, is_open, say
        self._note, self._log, self._ask = note, log, ask
        self._open_path, self._job, self._stop_job = open_path, job, stop_job
        self._view, self._why_job = view, why_job
        self._own: dict[str, tuple[Item, OwnFire]] = {}
        self._spoken: dict[str, int] = {}        # item -> its notice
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
                self._post(name, line["line"], line["open"], await asyncio.to_thread(self.standing.get, name))
            await asyncio.to_thread(self.standing.overdue)
        await self.fire()

    async def fire(self) -> None:
        """Take everything that is due, once each."""
        async with self._firing:
            for name in await asyncio.to_thread(self.standing.due):
                try:
                    firing = await asyncio.to_thread(self.standing.take, name)
                    if firing is not None:
                        await self._came_true(firing)
                except Exception as e:  # noqa: BLE001 - one item's trouble is not the next one's
                    print(f"agentd: autopilot: {name}: {type(e).__name__}: {e}", file=sys.stderr)
        await self.refresh()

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
        line = firing.line(now)
        found = [x.strip() for x in firing.out.splitlines() if x.strip()]
        opens = found[0] if item.path and not item.script and len(found) == 1 else ""
        # The line first, then the item: whatever happens between, it is said at least once.
        await asyncio.to_thread(self.standing.keep_line, item.name, line, firing.at, opens)
        await asyncio.to_thread(self.standing.done, firing)
        self._post(item.name, line, opens, item)
        what = "promise" if item.kind == "promise" else "watcher"
        self._note(f"the {what} “{item.title}” came true and the user was told")
        self._log({"t": now, "kind": "local", "prompt": what, "action": item.kind, "target": item.title,
                   "result": line, "ok": True, "made_by": item.turn})
        if item.run:
            try:
                await self._job(item.title, f"export OUT={shlex.quote(firing.out)}\n{item.run}" if firing.out else item.run)
            except JobError as e:
                await self._say(f"{item.title}: {e}", False)

    def _post(self, name: str, line: str, opens: str, item: Item | None) -> None:
        """The line above the pill. A watcher that speaks again takes its old line's place."""
        actions = [{"id": "open", "label": "Open", "style": "primary"}] if opens else []
        if item is not None and item.kind == "watch":
            actions.append({"id": "stop", "label": "Stop watching"})

        async def pressed(action: str) -> None:
            if action == "open":
                await self._open_path(opens)
            elif action == "stop":
                await self.act(name, "stop")
        said = self._spoken.get(name)
        if said is None or not self.notices.replace(said, line=line, tone="done", actions=actions, ttl=0,
                                                    handler=pressed):
            self._spoken[name] = self.notices.post(SOURCE, line, "done", actions, ttl=0, handler=pressed, keep=True)

    def _broken(self, item: Item, why: str) -> None:
        async def pressed(action: str) -> None:
            if action == "fix":
                folder = self.standing.folder(item.name)
                await self._ask(f"The check of “{item.title}” in Autopilot does not work any more. It is the script "
                                f"{folder}/check and it ends with 0 when it is so and 1 when it is not. Run it, "
                                "find out what is wrong and mend it.")
            elif action == "stop":
                await self.act(item.name, "stop")
        line = f"I cannot check “{item.title}”" + (f": {why}" if why else ".")
        self.notices.post(SOURCE, one_line(line, MAX_LINE), "error",
                          [{"id": "fix", "label": "Fix", "style": "primary"}, {"id": "stop", "label": "Stop"}],
                          handler=pressed)

    def notice_ended(self, notice_id: int) -> None:
        """The person put a line away, or pressed something on it: it is not said again."""
        for name, said in list(self._spoken.items()):
            if said == notice_id:
                del self._spoken[name]
                self.standing.drop_line(name)

    # -- the list --

    def _rows(self) -> list[dict]:
        """Blocking: reads the units and asks systemd."""
        items = [i for i in self.standing.items() if not i.own or i.name in self._own]
        return rows_of(items, self.standing.next_times() if items else {}, self.jobs.snapshot()["jobs"],
                       self.standing.now())

    async def show(self) -> tuple[bool, str]:
        """The word "autopilot": the card, and what the pill says beside it."""
        rows = await asyncio.to_thread(self._rows)
        await self._card(list_card(rows))
        n = len(rows)
        return True, "Nothing runs on its own." if not n else \
            f"{n} thing{'s run' if n > 1 else ' runs'} on {'their' if n > 1 else 'its'} own."

    async def refresh(self) -> None:
        """Draw the card again if it is the one on screen."""
        if self._is_open(CARD_ID):
            await self._card(list_card(await asyncio.to_thread(self._rows)))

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

    async def _act(self, name: str, verb: str) -> tuple[bool, str]:
        if name.startswith("job:"):
            if verb != "stop":
                return False, "A running job can only be stopped."
            row = next((j for j in (await asyncio.to_thread(self.jobs.snapshot))["jobs"] if f"job:{j['id']}" == name),
                       None)
            if row is None:
                return False, "That job has already ended."
            await self._stop_job(row["id"])
            return True, f"Stopped {row['title']}."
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
            return True, f"Stopped: {item.title}."
        return True, f"{'Resumed' if verb == 'resume' else 'Paused'}: {item.title}."

    def _forget_line(self, name: str) -> None:
        said = self._spoken.pop(name, None)
        if said is not None:
            self.notices.dismiss(said)
        self.standing.drop_line(name)

    async def card_action(self, row, action: str) -> None:
        """A button on a row of the card, or a click on the row (what it does, in the drawer)."""
        if action == "dismiss" or not isinstance(row, str):
            return
        if action != "open":
            await self.act(row, action)
        elif row.startswith("job:"):
            await self._why_job(row[len("job:"):])
        elif (item := await asyncio.to_thread(self.standing.get, row)) is not None:
            await self._view(item)

    # -- the agent's tools --

    async def tool(self, msg: dict, words: str, turn: int | None, alive: Callable[[], bool]) -> tuple[bool, str]:
        """promise, set_watcher and autopilot. Keeping something is the running turn's work, so a process that
        outlived its turn cannot; the list, and stopping, need none."""
        op = str(msg.get("op", ""))
        if op == "list":
            return True, as_text(await asyncio.to_thread(self._rows))
        if op in ("pause", "resume", "stop"):
            name = str(msg.get("name") or "").strip()
            if not name:
                return False, "Which one? `list` gives the names."
            if not name.startswith("job:"):
                found = await asyncio.to_thread(self.standing.find, name)
                if len(found) != 1:
                    return False, (f"Nothing in Autopilot is called {name[:60]!r}. `list` gives the names." if not found
                                   else "Which one: " + ", ".join(i.name for i in found[:6]) + "?")
                name = found[0].name
            return await self.act(name, op, speak=False)
        if op not in ("promise", "watch"):
            return False, f"Autopilot cannot {op or 'do that'}."
        if turn is None or not alive():
            return False, "That turn is over, so nothing was kept."
        try:
            added = await asyncio.to_thread(
                lambda: self.standing.add(op, msg.get("title"), msg.get("say"), at=msg.get("at"),
                                          check=msg.get("check"), every=msg.get("every"), path=msg.get("path"),
                                          run=msg.get("run"), words=words, turn=turn))
        except StandingError as e:
            return False, str(e)
        if added.item is None:
            return True, ("That is already so" + (f" ({one_line(added.out, 200)})" if added.out else "")
                          + ", so there is nothing to wait for and nothing was kept. Tell the user now"
                          + (", and run the command yourself." if msg.get("run") else "."))
        await self.refresh()
        return True, kept_text(added, self.standing.now())

    def names(self) -> list[tuple[str, str]]:
        """(name, title) of what the words "pause", "resume" and "stop" can mean. Blocking."""
        return [(i.name, i.title) for i in self.standing.items() if not i.own or i.name in self._own]


def kept_text(added: Added, now: float) -> str:
    """What the agent is told when something was kept."""
    item = added.item
    if item.due is not None:
        when = f"at {clock(item.due, now)}"
    elif item.path:
        when = f"when {Path(item.path).name or item.path} changes"
    else:
        when = f"by looking every {span(item.every or 0)}"
    if item.kind == "promise":
        return (f"Kept as {item.name}: the user is told once, {when}, after a restart too. Nothing more to do: say in "
                "one short sentence that you will tell them, and do not wait for it in this turn.")
    so = (" It is so right now, so it first speaks when that has changed and is so again, or when the check prints "
          "something else.") if added.already else ""
    return (f"Watching as {item.name}: the user is told each time, {when}, until they stop it.{so} Say so in one short "
            "sentence.")
