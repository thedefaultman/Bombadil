"""What Bombadil is holding, and what it knows about you: two built-in list cards, and the first one in words.

"what are you holding?" (and a click on the dot at rest) draws HOLDING: what waits for your Keep or for you, what it
is doing now and what you asked next, what stops it (a limit, no internet), what runs on its own, the loose ends and
how much it remembers. "what do you know about me?" draws MEMORY: your name and every fact, each with Forget.
Both are drawn from what the machine recorded, and no model is asked. Pure: agentd gathers, these arrange.
"""

import re

from . import autopilot
from .jobs import span

HOLDING_ID = "holding"
MEMORY_ID = "memory"
SOURCE = "holding"
MAX_ROWS = 40
BROWSER_ROW = "browser"

KEEP = "Waiting for your Keep"
YOURS = "Waiting for you"
NOW = "Now"
ASKS = "Your asks, waiting"
STOPPED = "What holds it up"
LOOSE = "Left unfinished"
KNOWS = "What I remember"
ABOUT = "About you"

_BAD_ID = re.compile(r"[^A-Za-z0-9_.:@/+=-]")


def safe_id(text) -> str:
    return _BAD_ID.sub("-", str(text))[:150] or "row"


def _row(rid: str, title: str, section: str, sub: str = "", state: str = "active", when: str = "",
         actions=(), opens: bool = False) -> dict:
    return {"id": rid, "title": title, "sub": sub, "when": when, "state": state, "section": section,
            "actions": list(actions), "opens": {"kind": "card", "value": rid} if opens else None}


def _keep_forget() -> list[dict]:
    return [{"id": "keep", "label": "Keep", "style": "primary"}, {"id": "forget", "label": "Forget"}]


def _split(fact: str) -> tuple[str, str]:
    """A row's title holds 80 characters and its second line 240: a longer fact is told in both."""
    return (fact, "") if len(fact) <= 80 else (fact[:77].rstrip() + "…", fact)


def held_rows(held: list[dict]) -> list[dict]:
    """A held fact says where it came from, and all of what Keep would keep: nobody is to press on words they did
    not see."""
    return [_row(h["id"], f"From {h['from']}" if h.get("from") else "Not your own words", KEEP, h["fact"], "warn",
                 actions=_keep_forget()) for h in reversed(held)]          # the newest first


def fact_rows(facts: list[str], ids) -> list[dict]:
    out = []
    for f in reversed(facts):          # the newest first
        title, more = _split(f)
        out.append(_row(ids(f), title, KNOWS, more, "ok", actions=[{"id": "forget", "label": "Forget"}]))
    return out


def rows(*, held=(), sessions=(), proposals=0, browser=None, now=None, asks=(), rest="", offline=False, running=None,
         loose=(), facts=0) -> list[dict]:
    """The holding card's rows, in the order they matter: what needs you, what it does now, what you asked next,
    what holds it up, what runs on its own (`running` is autopilot.rows_of), the loose ends and the memory.

    `browser` is None or the row over the pill ({"line", "host"}, browserd/tools.py) while the browser is the
    person's or a button in it waits for them; `now` has a {"turn", "title", "sub", "when"} for each task that runs;
    `asks` are {"turn", "prompt", "wait"}; `sessions` are {"key", "title", "sub"}."""
    out = list(held_rows(list(held)))
    out += [_row(f"dev:{safe_id(s['key'])}", s["title"], YOURS, s.get("sub") or "Asks for you", "warn",
                 opens=True) for s in sessions]
    if proposals:
        out.append(_row("drafts", f"{proposals} draft{'s' if proposals > 1 else ''} waiting for your press", YOURS,
                        "Nothing is sent until you press it", "warn"))
    if browser:
        out.append(_row(BROWSER_ROW, browser["line"], YOURS, browser.get("host", ""), "warn", opens=True))
    for one in now or ():
        # With several, each has its own Stop: Esc is for the one the pill shows.
        several = len(now) > 1
        out.append(_row(f"now:{one['turn']}" if several else "now", one["title"], NOW, one.get("sub", ""), "active",
                        one.get("when", ""), actions=[{"id": "stop", "label": "Stop"}] if several else []))
    for a in asks:
        out.append(_row(f"ask:{a['turn']}", a["prompt"], ASKS, a.get("wait") or "Next in line", "ok",
                        actions=[{"id": "stop", "label": "Remove"}]))
    if rest:
        out.append(_row("limit", rest, STOPPED, "Asks wait until it lifts", "warn"))
    if offline:
        out.append(_row("offline", "No internet", STOPPED, "Turns cannot reach the AI", "bad"))
    out += list(running or [])
    out += [_row(o["id"], o["text"], LOOSE, "", "ok", actions=[{"id": "done", "label": "Done"}]) for o in loose]
    what = "1 thing" if facts == 1 else f"{facts} things" if facts else "Nothing yet"
    out.append(_row("memory", "What I remember about you", KNOWS, what, "ok", opens=True))
    return out


def card(out: list[dict]) -> dict:
    shown = out[:MAX_ROWS]
    busy = any(r["id"] not in ("memory",) for r in out)
    if len(out) > MAX_ROWS:
        say = f"{MAX_ROWS} of {len(out)} are shown."
        shown = out[:MAX_ROWS - 1] + out[-1:]           # the way into the memory stays
    elif busy:
        say = "Click a row to see more. Press a button to change it."
    else:
        say = "Nothing is waiting, and nothing runs for you."
    return {"type": "list", "id": HOLDING_ID, "title": "What I am holding", "source": SOURCE, "rows": shown,
            "say": say}


def memory_card(name: str, facts: list[str], held: list[dict], ids, empty: str) -> dict:
    out = []
    if name:
        out.append(_row("name", f"You are {name}", ABOUT, "Say “call me …” to change it", "ok"))
    out += held_rows(held)
    out += fact_rows(facts, ids)
    if not facts:
        say = empty
    elif len(out) > MAX_ROWS:
        say = f"{MAX_ROWS} of {len(out)} are shown. The rest are in ~/.bombadil/memory.md."
    else:
        say = "It is all in ~/.bombadil/memory.md, which you can edit."
    return {"type": "list", "id": MEMORY_ID, "title": "What I know about you", "source": SOURCE,
            "rows": out[:MAX_ROWS], "say": say}


def as_text(out: list[dict]) -> str:
    """The holding card for the agent, which asked through its tool. What waits for Keep is counted and not said: it
    is other people's words, and telling the agent would put them back in front of it. So is the name of a button."""
    waiting = sum(1 for r in out if r["section"] == KEEP)
    lines, section = [], ""
    for r in out:
        if r["section"] == KEEP:
            continue
        if r["section"] != section:
            section = r["section"]
            lines.append(f"{section}:")
        if r["id"] == BROWSER_ROW:
            lines.append("- The user has the browser, or a button in it waits for their press")
            continue
        rid = f"{r['id']}: " if r["section"] in (LOOSE,) or r["section"] in autopilot.SECTIONS.values() else ""
        lines.append(f"- {rid}{r['title']}" + (f". {r['sub']}" if r["sub"] else "")
                     + (f" · {r['when']}" if r["when"] else ""))
    if waiting:
        lines.append(f"{waiting} thing{'s' if waiting > 1 else ''} read elsewhere wait{'' if waiting > 1 else 's'} for "
                     "the user's Keep. It is not yours to say or save.")
    return "\n".join(lines)


def age(started: float, now: float) -> str:
    return span(max(0.0, now - started)) if started else ""
