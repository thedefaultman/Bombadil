"""A warning before a laptop turns itself off: at 10% and again at 5% on battery, one line above the pill.

upower (the package turns it on) shuts the computer down when the battery is nearly empty, and nothing on the screen
said it was coming. agentd looks at /sys every half minute (the same reading as `bombadil battery`), posts the line as
a notice and takes it down once the charger is in. A level that has been said is said once: it is heard again only
after the battery has been charged back above REARM, so a loose plug does not repeat it.
"""

from typing import NamedTuple

from . import awake

LEVELS = (10, 5)     # percent, the higher first
REARM = 15           # charged back above this, both levels may be said again
POLL = 30.0          # seconds between looks
NONE_POLL = 600.0    # where there is no battery to read


class Line(NamedTuple):
    line: str
    tone: str


_LINES = {
    10: Line("Battery at {percent}%. Plug in the charger soon.", "error"),
    5: Line("Battery at {percent}%. Plug in now: the computer turns off when it is nearly empty.", "error"),
}


def read() -> tuple[bool, int | None]:
    """Is the computer fed from outside, and how full is it (None without a battery)."""
    return awake.external_power(), awake.battery_left()


class Warner:
    """What to do with the line after each reading: `look` answers a Line to say, `GONE` to take the line down, or
    None to leave things as they are."""

    GONE = "gone"

    def __init__(self):
        self.said = None          # the lowest level said since the battery was last above REARM
        self.up = False           # a line is up

    def look(self, external: bool, percent: int | None) -> "Line | str | None":
        if percent is not None and percent > REARM:
            self.said = None
        # (charged while it slept, a battery is full again before a charger is ever seen)
        if external or percent is None or percent > REARM:
            if self.up:
                self.up = False
                return self.GONE
            return None
        due = min((level for level in LEVELS if percent <= level), default=None)
        if due is None or (self.said is not None and due >= self.said):
            return None
        self.said, self.up = due, True
        line, tone = _LINES[due]
        return Line(line.format(percent=percent), tone)
