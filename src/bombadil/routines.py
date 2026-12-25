"""A routine's run: what the AI is told, and what is said about how it went.

standing.py keeps a routine as a systemd timer, and agentd runs it as an ordinary turn, so a run has a restore point,
its steps and its row in the log like any other. This is what is different about such a turn: nobody typed it, nobody
is there, and it starts a conversation of its own, so that neither the routine nor the person's own talk finds the
other's words in it.
"""

from . import plaintext
from .notices import MAX_LINE, one_line
from .standing import Item, clock, in_words

WHO = "routine"              # turn_start's asked_by, and the log row's origin
LONGEST = 3600.0             # seconds a run may take; then it is stopped, and that counts as a failure
OVERRAN = "It took longer than an hour, so I stopped it."


def shown(item: Item) -> str:
    """What the turn is called where a person sees it: the pill, the Now card, the restore point, the log."""
    return item.title


def prompt_of(item: Item) -> str:
    """The turn's prompt as it waits in the queue. A command goes as one, and needs no AI."""
    return shown(item) if item.model else f"!{item.run}"


def told(item: Item, now: float, away: bool) -> str:
    """What the AI reads: where these words come from, and then what to do."""
    said = f" They set it up by saying: “{item.words}”." if item.words else ""
    there = "They are away and cannot answer, so ask nothing and decide yourself." if away else \
        "Nobody typed this now, so ask nothing and decide yourself."
    return (f"[This is the user's routine “{item.title}”, which runs {in_words(item.when)}. It is "
            f"{clock(now, now)} now.{said} {there} Do what it says below once and nothing besides, and do not set up "
            "another routine. Move files to the trash with `gio trash` and do not delete them. End with one plain "
            "sentence that says what you did or found, and say so when there was nothing to do"
            + ("; they read that sentence when they are back" if item.tell else "") + f".]\n\n{item.run}")


def closing(item: Item, text: str) -> str:
    """A run's last words as one line: the whole answer of the AI, the last line of what a command printed."""
    lines = [x for x in (plaintext.strip(x).strip() for x in str(text or "").splitlines()) if x]
    if not lines:
        return ""
    if not item.model:
        lines = lines[-2:] if lines[-1].startswith("(exit ") else lines[-1:]
    return one_line(" ".join(lines), MAX_LINE)
