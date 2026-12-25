"""The card behind the clock (and behind "updates"): one quiet row about what is waiting, from updates.json."""

from . import count_of, plural

CARD_ID = "updates"
UPDATE = "update"      # the row's button: agentd queues the update


def _ago(seconds: float) -> str:
    if seconds < 3600:
        return "within the hour"
    if seconds < 36 * 3600:
        return f"{plural(round(seconds / 3600), 'hour')} ago"
    return f"{plural(round(seconds / 86400), 'day')} ago"


def summary(waiting: dict) -> str:
    """"214 updates, 4 of them security fixes", or "" when nothing is waiting."""
    n, fixes = count_of(waiting.get("count")), count_of(waiting.get("security"))
    if not n:
        return ""
    words = plural(n, "update")
    if fixes:
        words += (f", {fixes} of them security fixes" if fixes > 1 else ", 1 of them a security fix") \
            if n > 1 else ", a security fix"
    return words


def stale(waiting: dict, now: float) -> bool:
    """Is the last look too old to answer "check for updates" from?"""
    checked = waiting.get("checked")
    return not isinstance(checked, (int, float)) or now - checked > 3600


def answer(waiting: dict, now: float) -> str:
    """The line for "updates", which says how old it is when it is not of now."""
    if not waiting:
        return "I could not look for updates just now."
    words = summary(waiting) or "Everything is up to date"
    if stale(waiting, now) and isinstance(waiting.get("checked"), (int, float)):
        return f"{words}, as of {_ago(now - waiting['checked'])}. I could not look just now."
    return words if summary(waiting) else f"{words}."


def build(waiting: dict, now: float, running: bool = False) -> dict:
    """The list card. `running`: an update is under way, so there is no button to start another."""
    checked = waiting.get("checked")
    looked = f"Looked {_ago(max(0.0, now - checked))}" if isinstance(checked, (int, float)) else ""
    button = [] if running else [{"id": UPDATE, "label": "Update now", "style": "primary"}]
    words = summary(waiting)
    rows = []
    if not waiting:
        rows.append({"id": "all", "title": "Not looked yet", "state": "new", "actions": button,
                     "sub": "It looks every few hours while this computer is plugged in."})
    elif not words:
        rows.append({"id": "all", "title": "Everything is up to date", "state": "ok", "sub": looked, "actions": []})
    else:
        ready = "Downloaded and ready. " if waiting.get("downloaded") else ""
        rows.append({"id": "all", "title": words, "state": "new", "actions": button,
                     "sub": (ready + ("Updating now." if running else looked)).strip()})
    for i, note in enumerate(waiting.get("news") or []):
        if isinstance(note, dict) and i < 3:
            rows.append({"id": f"news:{i}", "title": str(note.get("title", "")), "state": "warn", "actions": [],
                         "sub": "Arch says a step is needed. It is done first."})
    aur = [a for a in waiting.get("aur") or [] if isinstance(a, list) and a]
    if aur:
        rows.append({"id": "aur", "title": f"{plural(len(aur), 'program')} from the AUR", "state": "new", "actions": [],
                     "sub": "Read before built: " + ", ".join(str(a[0]) for a in aur[:6])})
    return {"type": "list", "id": CARD_ID, "title": "Updates", "source": "updates", "rows": rows,
            "say": "Type “update” any time. You can say “keep it updated every Sunday night”."}
