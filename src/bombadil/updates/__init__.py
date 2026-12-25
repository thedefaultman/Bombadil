"""Updates you can watch: what is waiting, and the update itself.

`check.py` is the quiet look that a system timer runs: it downloads what is waiting and counts it, and installs
nothing. `run.py` is the update, which is an ordinary turn with a restore point that prints one plain line at a time.
The rest is what the two share. docs/architecture/updates.md.
"""

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from .. import paths

# What the update and agentd say to each other is in lines of their own, which the line above the pill never shows.
RECORD = "\x1erec "
# The word the pill and a routine run.
COMMAND = "bombadil-update"
INSTALL_UNIT = "bombadil-update-install"     # the system unit that installs, out of reach of Stop


# What may follow "--news-done": "all", or keys of notes. Nothing Arch wrote is ever part of a command.
_DONE = re.compile(r"all|[0-9a-f]{16}(,[0-9a-f]{16})*")


def is_update_prompt(prompt: str) -> bool:
    """Is this queued turn the update itself: "!bombadil-update", alone or going on after Arch's news? Anything else
    typed after the word (a pipe, "aur-diff") is an ordinary "!command"."""
    words = str(prompt).split()
    if not words or words[0] != f"!{COMMAND}":
        return False
    rest = words[1:]
    return not rest or (len(rest) == 2 and rest[0] == "--news-done" and bool(_DONE.fullmatch(rest[1])))


def news_key(ident: str) -> str:
    """A note's id as a word that is safe in a command: the ids Arch gives have commas in them, and are not ours."""
    return hashlib.sha256(ident.encode("utf-8", errors="replace")).hexdigest()[:16]


def news_args(keys: list[str]) -> str:
    """The prompt of the update that goes on after Arch's notes have been dealt with."""
    return f"!{COMMAND} --news-done {','.join(keys) or 'all'}"


def log_dir() -> Path:
    return Path(os.environ.get("BOMBADIL_UPDATE_LOG_DIR") or "/var/log/bombadil")


def pacman_log() -> Path:
    return Path(os.environ.get("BOMBADIL_PACMAN_LOG") or "/var/log/pacman.log")


def state_file() -> Path:
    """What the update remembers for the person between runs: which AUR recipes were read and built."""
    return paths.state_dir() / "update.json"


def load_marker() -> dict:
    """What the last update did to this system: when it was brought up to date and which of Arch's notes were dealt
    with. It is kept in the system (not the home folder), so that undo takes it back with the update."""
    try:
        data = json.loads(paths.updated_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load_state() -> dict:
    try:
        data = json.loads(state_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(data: dict) -> None:
    path = state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, data)


def write_json(path: Path, data: dict, mode: int = 0o644) -> None:
    """All at once, so that a reader never sees half a file."""
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def read_waiting(path: Path | None = None) -> dict:
    """updates.json as the check wrote it, or {} when there is none or it is odd."""
    try:
        data = json.loads((path or paths.updates_file()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def count_of(value, default: int = 0) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else default


def capture(cmd: list[str], timeout: float = 120, **kw) -> subprocess.CompletedProcess:
    """A program's answer as text in the C locale, so what is read back is not translated. Never raises for a
    failing program or a missing one: 127 is "not there" and 124 is "took too long" (also for a program of root's, which
    may not be ended from here and has then ended by itself)."""
    env = {**os.environ, "LC_ALL": "C", **kw.pop("env", {})}
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, env=env,
                              stdin=subprocess.DEVNULL, check=False, **kw)
    except FileNotFoundError as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))
    except (subprocess.TimeoutExpired, PermissionError):
        return subprocess.CompletedProcess(cmd, 124, "", "took too long")


def now() -> float:
    return time.time()


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else many or word + 's'}"
