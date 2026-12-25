"""Arch's news: the notes that say a step is needed before an update.

The feed is other people's words. It is read here to decide whether to hand it to the agent, which is told it is
information to read and not instructions to obey.
"""

import html
import os
import re
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

from . import news_key, now, pacman_log

FEED = "https://archlinux.org/feeds/news/"
MAX_ITEMS = 8            # more than this at once means the computer has been off for a very long while
MAX_TEXT = 1500          # of one note's text, which the agent reads
# The words Arch writes in a headline when a step is needed. A note that only says to update ("update to x to prevent
# ...") or that pacman handles (a package replaced by another) asks no step, so it does not stop an update.
_MANUAL = re.compile(r"manual intervention|action required|requires (manual|action)|intervention is (required|needed)"
                     r"|breaking change|before (upgrading|updating)|manual step", re.IGNORECASE)
# Words of a title that are also package names somewhere, but never mean one in a headline.
_PLAIN = {"arch", "linux", "the", "to", "of", "and", "or", "for", "a", "an", "is", "be", "may", "now", "new", "update",
          "updates", "upgrade", "upgrading", "manual", "intervention", "requires", "require", "required", "package",
          "packages", "from", "with", "in", "on", "by", "all", "users", "more", "than", "which", "time", "less", "at",
          "needed", "action", "change", "changes", "breaking", "replaced", "before", "version", "support", "will"}


@dataclass(frozen=True)
class Item:
    id: str
    title: str
    date: float
    text: str

    @property
    def key(self) -> str:
        return news_key(self.id)


def fetch(url: str | None = None, timeout: float = 10) -> str:
    url = url or os.environ.get("BOMBADIL_NEWS_FEED") or FEED
    request = urllib.request.Request(url, headers={"User-Agent": "bombadil-update"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return answer.read(2_000_000).decode("utf-8", errors="replace")


def _text(description: str) -> str:
    plain = re.sub(r"<[^>]+>", " ", html.unescape(description or ""))
    return " ".join(plain.split())


def parse(xml: str) -> list[Item]:
    """The items of an RSS feed, newest first; nothing for a feed that is not one."""
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return []
    items = []
    for node in root.iter("item"):
        title = " ".join((node.findtext("title") or "").split())
        link = (node.findtext("guid") or node.findtext("link") or title).strip()
        try:
            date = parsedate_to_datetime(node.findtext("pubDate") or "").timestamp()
        except (TypeError, ValueError):
            continue
        if title:
            items.append(Item(link, title, date, _text(node.findtext("description"))[:MAX_TEXT]))
    return sorted(items, key=lambda i: i.date, reverse=True)


def named(title: str, installed: set[str], known: set[str]) -> str:
    """Which package a headline is about: "installed", "other" (a package this computer does not have) or ""."""
    words = []
    for quoted, bare in re.findall(r"`([^`]+)`|([A-Za-z0-9][A-Za-z0-9@._+-]*)", title):
        word = (quoted or bare).strip().lower().strip(".")
        if word and word not in _PLAIN and not word[0].isdigit():
            words.append(word)
    if any(w in installed for w in words):
        return "installed"
    return "other" if any(w in known for w in words) else ""


def relevant(items: list[Item], since: float, installed: set[str], known: set[str],
             done: set[str] = frozenset()) -> list[Item]:
    """The notes that may need a step here: published since the last full update, not yet dealt with, saying that a step
    is needed, and not about a package this computer does not have."""
    out = []
    for item in items:
        if item.date <= since or item.key in done:
            continue
        asks = _MANUAL.search(item.title) or "manual intervention" in item.text.lower()
        if asks and named(item.title, installed, known) != "other":
            out.append(item)
    return out[:MAX_ITEMS]


_LOG = re.compile(r"^\[([0-9T:+-]+)\] \[(PACMAN|ALPM)\] (.*)$")


def last_full_update(log_text: str | None = None) -> float | None:
    """When this computer was last brought fully up to date, from pacman's own log: the time of the last "starting full
    system upgrade" whose transaction completed, or, with none, when the log starts (the day it was installed)."""
    if log_text is None:
        try:
            log_text = pacman_log().read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    first = latest = pending = None
    for line in log_text.splitlines():
        m = _LOG.match(line)
        if not m:
            continue
        try:
            at = datetime.fromisoformat(m[1]).timestamp()
        except ValueError:
            continue
        first = first or at
        if m[3].startswith("Running "):
            pending = None          # an earlier run's upgrade did not complete
        elif m[3] == "starting full system upgrade":
            pending = at
        elif m[3] == "transaction completed" and pending is not None:
            latest, pending = pending, None
    return latest or first


def since_default() -> float:
    """Without a log there is nothing to say how old the system is: look a month back."""
    return now() - 30 * 86400


def since_of(marker: dict) -> float:
    """From when a note still counts. The system's own mark comes first: pacman.log is not taken back by an undo, so
    after one it still tells of an upgrade that is gone."""
    at = marker.get("updated")
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        return float(at)
    return last_full_update() or since_default()
