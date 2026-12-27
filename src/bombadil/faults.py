"""A fault of Bombadil's own, written down where the person can be told and a fix can start from.

A service or a setup walk that fails in a way of its own calls `report`. It appends one row to faults.jsonl and pokes
agentd, which says it once, with a button that starts a fix (docs/architecture/self-fix.md). Only Bombadil's own
failures belong here: a mistyped address is the person's to see where they typed it. Something that stopped working by
itself belongs here even where the cause may turn out to be a sign-in: the turn looks and says so. What a row holds
stays on this computer.

It never raises and never waits long: it is called from the handlers of things that are already going wrong.
"""

import json
import os
import re
import socket
import sys
import time
import uuid

from . import paths

KEEP = 200            # rows kept
MAX_WORDS = 200
MAX_DETAIL = 2000
# Shapes that are never written down, whoever passes them: a row is read by the agent and by anyone at the computer.
_SECRETS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?i)\b(?:bearer|basic)\s+[\w.~+/=-]{8,}"), "<token>"),
    (re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|authorization)(\s*[=:]\s*)\S+"),
     r"\1\2<secret>"),
    (re.compile(r"(?i)\b(https?://[^\s/?#]+)/[^\s'\"<>)]*(?:private|secret|token|key)[^\s'\"<>)]*"), r"\1/<private>"),
    (re.compile(r"\b(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{32,}\b"), "<token>"),
)


def scrub(text: str) -> str:
    for pattern, put in _SECRETS:
        text = pattern.sub(put, text)
    return text


def file():
    return paths.state_dir() / "faults.jsonl"


def read(path=None) -> list[dict]:
    """The rows, oldest first. A line that is not a row is skipped."""
    out = []
    try:
        lines = (path or file()).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            out.append(row)
    return out


def get(fault_id: str) -> dict | None:
    return next((r for r in reversed(read()) if r["id"] == fault_id), None)


def report(part: str, what: str, detail: str = "", poke: bool = True) -> str | None:
    """Write down that `part` (mail, calendar, connect...) failed. `what` says what failed, in a few words and with
    nothing of the person's in it; `detail` is what a fix starts from. The line the person sees is not made of either
    (fix_lines.PARTS). Returns the row's id, or None."""
    row = {"id": uuid.uuid4().hex[:12], "t": time.time(), "part": str(part)[:20],
           "what": scrub(" ".join(str(what).split()))[:MAX_WORDS], "detail": scrub(str(detail))[:MAX_DETAIL]}
    try:
        path = file()
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = read(path)
        if len(rows) >= KEEP:
            paths.replace_text(path, "".join(json.dumps(r) + "\n" for r in rows[-(KEEP // 2):]))
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    except (OSError, ValueError) as e:
        print(f"faults: {type(e).__name__}: {e}", file=sys.stderr)
        return None
    if poke:
        _poke(row["id"])
    return row["id"]


def _poke(fault_id: str) -> None:
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1.0)
            s.connect(str(paths.socket_path()))
            s.sendall((json.dumps({"type": "fault", "id": fault_id}) + "\n").encode())
    except OSError:
        pass      # agentd reads the file when it next starts
