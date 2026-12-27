"""Where Bombadil keeps things. Every location can be overridden by env var for development."""

import os
import tempfile
from pathlib import Path


def _env_path(var: str, default: Path) -> Path:
    value = os.environ.get(var)
    return Path(value).expanduser() if value else default


def replace_text(path: Path, text: str) -> None:
    """Write a file beside itself and move it into place, so a reader meanwhile sees the old or the new, whole."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def home() -> Path:
    return Path.home()


def runtime_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return _env_path("BOMBADIL_RUNTIME", Path(base) / "bombadil")


def socket_path() -> Path:
    return _env_path("BOMBADIL_SOCKET", runtime_dir() / "agentd.sock")


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(home() / ".local" / "state")
    return _env_path("BOMBADIL_STATE", Path(base) / "bombadil")


def mail_tried_file() -> Path:
    """Domains of mail accounts that could not be set up, one to a line. A fix is not sent with one in it."""
    return state_dir() / "mail-tried-domains"


def persona_file() -> Path:
    return config_dir() / "persona.toml"


def ledger_file() -> Path:
    return state_dir() / "said.json"


def greeted_marker() -> Path:
    return runtime_dir() / "greeted"


def updates_file() -> Path:
    return _env_path("BOMBADIL_UPDATES", Path("/var/lib/bombadil/updates.json"))


def updated_file() -> Path:
    return _env_path("BOMBADIL_UPDATED", Path("/var/lib/bombadil/updated.json"))


def voice_lines() -> Path:
    # Resolved like mcp_server._share(): /usr/share/bombadil/share when installed, the checkout otherwise.
    default = Path(__file__).resolve().parents[2] / "share" / "voice" / "lines.toml"
    return _env_path("BOMBADIL_VOICE_LINES", default)


def localtime_link() -> Path:
    return _env_path("BOMBADIL_LOCALTIME", Path("/etc/localtime"))


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(home() / ".config")
    return _env_path("BOMBADIL_CONFIG", Path(base) / "bombadil")


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(home() / ".local" / "share")
    return _env_path("BOMBADIL_DATA", Path(base) / "bombadil")


def notes_dir() -> Path:
    return _env_path("BOMBADIL_NOTES", home() / "Notes")


def apps_dir() -> Path:
    return _env_path("BOMBADIL_APPS", home() / "Apps")


def memory_file() -> Path:
    # No override: the brain reads this file by its place (brain/witnesses.Memory), and so must agentd.
    return home() / ".bombadil" / "memory.md"


def claude_dir() -> Path:
    return _env_path("CLAUDE_CONFIG_DIR", home() / ".claude")


def codex_dir() -> Path:
    return _env_path("CODEX_HOME", home() / ".codex")


def share_dir() -> Path:
    return _env_path("BOMBADIL_SHARE", Path("/usr/share/bombadil"))


def version_file() -> Path:
    """The line `YYYY.MM.DD (commit)` that the package build writes beside the tree (version.py)."""
    return share_dir() / "VERSION"


def install_record() -> Path:
    """What the installer wrote about this system: when it was installed or refreshed (version.py)."""
    return _env_path("BOMBADIL_INSTALL_RECORD", Path("/var/lib/bombadil/install.json"))


def turns_log() -> Path:
    return state_dir() / "turns.jsonl"


def projects_dir() -> Path:
    return _env_path("BOMBADIL_PROJECTS", home() / "Projects")


def dev_dir() -> Path:
    """Where the coding sessions' registry and last screens live."""
    return state_dir() / "dev"


def loop_dir() -> Path:
    """What the self-improvement loop keeps: counts, findings, reports, and what the bar and agentd
    report about themselves. Outside the restore points, so an undo never rewinds a count."""
    return _env_path("BOMBADIL_LOOP", state_dir() / "loop")


def loop_db() -> Path:
    return loop_dir() / "loop.db"


def words_file() -> Path:
    """The words Bombadil made from what you keep asking (launcher.py reads them)."""
    return config_dir() / "words.toml"


def is_turn_row(row) -> bool:
    """Is this row of turns.jsonl a turn? The log also holds launcher actions (kind "local")
    and the self-improvement loop's rows (kind "improve"); a turn's row has no kind, so any
    other kind, including one added later, is not counted as a turn."""
    return isinstance(row, dict) and row.get("kind") in (None, "turn")


def brain_socket() -> Path:
    return _env_path("BOMBADIL_BRAIN_SOCKET", runtime_dir() / "brain.sock")


def brain_db() -> Path:
    return _env_path("BOMBADIL_BRAIN_DB", state_dir() / "brain.db")


def desk_file() -> Path:
    return state_dir() / "desk.toml"


def jobs_dir() -> Path:
    return state_dir() / "jobs"


def standing_dir() -> Path:
    """One folder for each promise and watcher: its check, and what it found the last time (standing.py)."""
    return state_dir() / "standing"


def user_units() -> Path:
    """The person's own systemd units, where promises and watchers are files that systemd runs (standing.py)."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(home() / ".config")
    return _env_path("BOMBADIL_UNITS", Path(base) / "systemd" / "user")


def home_file() -> Path:
    """What homefix has done in this home, step by step (homefix.py)."""
    return state_dir() / "home.json"


def tips_file() -> Path:
    """What the Tips card has taught: the day it began, the days of use, the tips tried (tips.py)."""
    return state_dir() / "tips.json"


def tips_table() -> Path:
    """The tips themselves: share/tips beside this package, so a checkout runs its own and the ISO runs
    /usr/share/bombadil/share/tips."""
    return Path(__file__).resolve().parents[2] / "share" / "tips" / "tips.toml"


def leaving_table() -> Path:
    """The buttons that are the person's to press (browserd/leaving.py), beside this package like the tips. No variable
    moves it: what a guard reads should not hang on what somebody put in the environment."""
    return Path(__file__).resolve().parents[2] / "share" / "bombadil" / "leaving.toml"


def mail_socket() -> Path:
    return _env_path("BOMBADIL_MAIL_SOCKET", runtime_dir() / "mail.sock")


def mail_db() -> Path:
    return _env_path("BOMBADIL_MAIL_DB", state_dir() / "mail.db")


def mail_files() -> Path:
    """Copies of a draft's attachments and the attachments being fetched: nothing else."""
    return _env_path("BOMBADIL_MAIL_FILES", state_dir() / "mail")


def mail_profile() -> Path:
    """Thunderbird's profile, the engine's own copy of the mail."""
    return _env_path("BOMBADIL_MAIL_PROFILE", data_dir() / "mail")


def press_log() -> Path:
    return _env_path("BOMBADIL_PRESS_LOG", state_dir() / "presses.jsonl")


def connect_socket() -> Path:
    return _env_path("BOMBADIL_CONNECT_SOCKET", Path("/run/bombadil-connect/connect.sock"))


def connect_state() -> Path:
    """The connection service's own directory (its database, with the tokens). Not the person's: only the
    service's user can read it."""
    return _env_path("BOMBADIL_CONNECT_STATE", Path("/var/lib/bombadil-connect"))


def browserd_socket() -> Path:
    return _env_path("BOMBADIL_BROWSERD_SOCKET", runtime_dir() / "browserd.sock")


def proposals_file() -> Path:
    """What waits for a press: the open proposals (docs/CONNECT.md)."""
    return _env_path("BOMBADIL_PROPOSALS", state_dir() / "proposals.json")


def own_command(name: str) -> str:
    """Our own command, the checkout's when this runs from one (as launcher._bombadil does)."""
    local = Path(__file__).resolve().parents[2] / "bin" / name
    return str(local) if local.exists() else f"/usr/bin/{name}"
