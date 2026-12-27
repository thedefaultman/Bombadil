"""Slide app windows in and out: each app lives in its own Hyprland special workspace.

`prepare()` adds a runtime window rule before the app's window first maps, so it opens
floating, at its own size (shrunk by `fit()` when the screen is too small), where `spot()` says (centered,
or higher, so that it ends above the line over the pill), straight into `special:app-<name>` (and therefore
slides in). After that, showing and hiding is showing and hiding that special workspace.
Everything here returns a short sentence and is a no-op without Hyprland (dev machines,
tests). No Qt: os-mcp and the bar's `bombadil-app close` use this too.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from .. import apps, hypr

NO_HYPRLAND = "Hyprland is not running"
MARGIN = 24           # logical px kept free at each side of a window that had to be shrunk to fit
TOP = 13              # and above it: the gap and the border that windows have (share/hypr/bombadil.lua)
LINE_ROOM = 96        # the height left for the line above the pill, which reserves no space (StatusLine.qml)
CHIP_ROW = 36         # the row of app chips the bar adds, and reserves, once an app has a window
BELOW = 8 + LINE_ROOM + 4   # under a window: the line's gap to what the bar reserves, the line, a few px clear
MIN_SIZE = (240, 160)
_RUN_RE = re.compile(r"bombadil-app run ([a-z0-9][a-z0-9-]*)$")


def _check(name: str) -> str:
    if not apps.NAME_RE.match(name):
        raise ValueError(f"bad app name {name!r}")
    return name


def lua_str(s: str) -> str:
    """A double-quoted Lua string literal for any text."""
    out = []
    for ch in s:
        if ch in '"\\':
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append(f"\\{ord(ch):03d}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def workspace(name: str) -> str:
    return f"special:app-{_check(name)}"


def rule_lua(name: str, w: int, h: int, at: tuple[int, int] | None = None) -> str:
    """The runtime window rule. Named per app, so calling it again updates the same rule. With `at` the window
    opens there and not centered. Never both in one rule: each undoes the other, and which comes last in a Lua
    table is not fixed. A later rule's word wins, also over the config's `center` for every app."""
    cls = f"^(bombadil-app-{_check(name)})$"
    where = "center = true" if at is None else f"move = {{ {int(at[0])}, {int(at[1])} }}"
    return (f"hl.window_rule({{ name = {lua_str('bombadil-app-' + name)}, match = {{ class = {lua_str(cls)} }}, "
            f"float = true, {where}, size = {{ {int(w)}, {int(h)} }}, workspace = {lua_str(workspace(name))} }})")


def show_lua(name: str) -> str:
    # focus() shows a special workspace without toggling it (a no-op when already shown).
    return f"hl.dsp.focus({{ workspace = {lua_str(workspace(name))} }})"


def toggle_lua(name: str) -> str:
    return f"hl.dsp.workspace.toggle_special({lua_str('app-' + _check(name))})"


def _hypr(h: hypr.Hyprland | None) -> hypr.Hyprland:
    return h if h is not None else hypr.Hyprland()


# What hypr.request raises before it has sent anything: no socket, or nobody listening.
_NOT_SENT = (RuntimeError, ConnectionRefusedError, FileNotFoundError)


def _send(h: hypr.Hyprland, command: str, tries: int = 3) -> str:
    """One IPC request. Only a failed connect is tried again: Hyprland runs a request it has
    read even after the client gave up on the answer, so one that was sent is never sent twice
    (a second toggle_special would undo the first). The wait for the answer is hypr's own."""
    err: Exception | None = None
    for attempt in range(tries):
        try:
            reply = h.request(command).strip()
        except _NOT_SENT as e:
            err = e
            time.sleep(0.1 * (attempt + 1))
            continue
        except OSError as e:
            err = e
        else:
            if reply and "timed out" not in reply:
                return reply
            err = RuntimeError(reply or "no reply")
        break
    raise RuntimeError(f"Hyprland did not take {command[:60]!r}: {err}")


def _dispatch(h: hypr.Hyprland, expr: str) -> str:
    # With a Lua config, a raw `dispatch X` request runs `return hl.dispatch(X)`.
    reply = _send(h, f"dispatch {expr}")
    if reply != "ok":
        raise RuntimeError(f"hl.dispatch({expr}): {reply}")
    return reply


def _monitors(h: hypr.Hyprland, strict: bool = False) -> list[dict]:
    """The monitors; [] when Hyprland does not answer (raises then, when strict)."""
    try:
        return json.loads(_send(h, "j/monitors"))
    except (RuntimeError, ValueError):
        if strict:
            raise
        return []


def running() -> dict[str, list[int]]:
    """Running apps: name -> pids of their `bombadil-app run <name>` processes (not this one)."""
    try:
        r = subprocess.run(["pgrep", "-a", "-f", r"bombadil-app run [a-z0-9-]+$"],
                           capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    found: dict[str, list[int]] = {}
    for line in r.stdout.splitlines():
        pid, _, cmd = line.strip().partition(" ")
        m = _RUN_RE.search(cmd)
        if m and pid.isdigit() and int(pid) != os.getpid():
            found.setdefault(m.group(1), []).append(int(pid))
    return found


def is_running(name: str) -> bool:
    return _check(name) in running()


def shown(h: hypr.Hyprland | None = None) -> set[str]:
    """Apps whose drawer is on screen (on any monitor)."""
    h = _hypr(h)
    if not h.available:
        return set()
    names = {m.get("specialWorkspace", {}).get("name", "") for m in _monitors(h)}
    return {n.removeprefix("special:app-") for n in names if n.startswith("special:app-")}


def _has_app_window(h: hypr.Hyprland) -> bool:
    try:
        return any(str((c.get("workspace") or {}).get("name", "")).startswith("special:app-") for c in h.clients())
    except (OSError, RuntimeError, ValueError, AttributeError):
        return False


def _screen(h: hypr.Hyprland) -> tuple[float, float, float, float, float, float] | None:
    """The focused monitor in logical px: width, height and what is reserved at the left, top, right and bottom
    (the bar). The row of app chips is counted before it exists: the bar reserves it only once the first app has a
    window, and Hyprland does not move a window that is already there."""
    mons = [m for m in _monitors(h) if isinstance(m, dict)]
    m = next((m for m in mons if m.get("focused")), mons[0] if mons else None)
    if m is None:
        return None
    try:
        scale = float(m.get("scale") or 1)
        w, h_ = float(m["width"]) / scale, float(m["height"]) / scale
        if int(m.get("transform") or 0) % 2:   # rotated a quarter turn
            w, h_ = h_, w
        left, top, right, bottom = ([float(x) for x in m.get("reserved") or []] + [0.0] * 4)[:4]
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    if bottom > 0 and not _has_app_window(h):
        bottom += CHIP_ROW
    return w, h_, left, top, right, bottom


def usable_area(h: hypr.Hyprland | None = None) -> tuple[int, int] | None:
    """The focused monitor's room for a window in logical px: without the bar, less a margin and
    the room the status line takes above the prompt (it reserves no space, so a window that reaches
    down into it would sit under it)."""
    h = _hypr(h)
    if not h.available:
        return None
    screen = _screen(h)
    if screen is None:
        return None
    w, h_, left, top, right, bottom = screen
    return int(w - left - right - 2 * MARGIN), int(h_ - top - bottom - TOP - BELOW)


def spot(w: int, h_: int, h: hypr.Hyprland | None = None) -> tuple[int, int] | None:
    """Where a w x h window opens on the focused monitor, counted from the monitor's corner: the middle of what
    the bar leaves free, moved up as far as it takes to end above the line. None without Hyprland."""
    h = _hypr(h)
    if not h.available:
        return None
    screen = _screen(h)
    if screen is None:
        return None
    sw, sh, left, top, right, bottom = screen
    x = left + max(0.0, (sw - left - right - w) / 2)
    y = max(top + TOP, min(top + (sh - top - bottom - h_) / 2, sh - bottom - BELOW - h_))
    return int(x), int(y)


def fit(w: int, h_: int, room: tuple[int, int] | None) -> tuple[int, int]:
    """w x h, shrunk to `room` (from usable_area) where it is bigger; as it is without one."""
    if room is None:
        return int(w), int(h_)
    return min(int(w), max(room[0], MIN_SIZE[0])), min(int(h_), max(room[1], MIN_SIZE[1]))


def prepare(name: str, w: int, h_: int, h: hypr.Hyprland | None = None,
            at: tuple[int, int] | None = None) -> str:
    """Before the window first maps: open it floating, w x h, in its drawer, at `at` (from spot()) or centered.
    Never raises: the app opens as a plain window when Hyprland does not answer."""
    h = _hypr(h)
    if not h.available:
        return f"{NO_HYPRLAND}; {name} opens as a plain window"
    try:
        reply = _send(h, "eval " + rule_lua(name, w, h_, at))
    except (OSError, RuntimeError) as e:
        return f"could not add the window rule for {name}, it opens as a plain window: {e}"
    if reply != "ok":
        return f"could not add the window rule for {name}: {reply}"
    return f"{name} opens in its drawer at {int(w)}x{int(h_)}"


def show(name: str, h: hypr.Hyprland | None = None, start: bool = True) -> str:
    """Slide the app in, starting it first if it is not running (unless start=False:
    the app itself asking, which is running by definition)."""
    _check(name)
    if start and not is_running(name):
        apps.run(name)
        return f"started {name}; it slides in when its window opens"
    h = _hypr(h)
    if not h.available:
        return f"{NO_HYPRLAND}; {name} is running"
    _dispatch(h, show_lua(name))
    return f"{name} shown"


def hide(name: str, h: hypr.Hyprland | None = None) -> str:
    """Slide the app out if it is on screen. It keeps running."""
    h = _hypr(h)
    ws = workspace(name)
    if not h.available:
        return f"{NO_HYPRLAND}; nothing to hide"
    # Strict: no answer is not "not on screen", the drawer may well be.
    on = [m for m in _monitors(h, strict=True) if m.get("specialWorkspace", {}).get("name") == ws]
    if not on:
        return f"{name} is not on screen"
    # toggle_special acts on the focused monitor; elsewhere it would move the drawer here.
    if not on[0].get("focused", True):
        _dispatch(h, f"hl.dsp.focus({{ monitor = {lua_str(on[0].get('name', ''))} }})")
    _dispatch(h, toggle_lua(name))
    return f"{name} hidden"


def toggle(name: str, h: hypr.Hyprland | None = None, start: bool = True) -> str:
    h = _hypr(h)
    if _check(name) in shown(h):
        return hide(name, h)
    return show(name, h, start)


def _signal_all(pids: list[int], sig: int) -> None:
    for pid in pids:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass


def kill_children(parent: int) -> None:
    """SIGKILL every process `parent` started, each with its process group: a Command's program
    runs in a session of its own (with whatever `sh -c "a | b"` forked), which outlives the app."""
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            fields = Path(entry.path, "stat").read_text().rpartition(")")[2].split()
            pid, ppid, pgrp = int(entry.name), int(fields[1]), int(fields[2])
        except (OSError, IndexError, ValueError):
            continue
        if ppid != parent:
            continue
        try:
            if pgrp == pid:
                os.killpg(pid, signal.SIGKILL)
            else:
                os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


def _kill(pid: int) -> None:
    """SIGKILL an app with its Commands' programs: nothing reaps those once the app is gone."""
    try:
        os.kill(pid, signal.SIGSTOP)   # nothing new starts while its programs are killed
        kill_children(pid)
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _gone(name: str, wait: float) -> bool:
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if name not in running():
            return True
        time.sleep(0.1)
    return name not in running()


def close(name: str, wait: float = 3.0) -> str:
    """Quit the app. SIGTERM lets it save its state first; an app that does not quit in
    `wait` seconds (stuck in a loop, so its handler never runs) is killed."""
    pids = running().get(_check(name), [])
    if not pids:
        return f"{name} is not running"
    _signal_all(pids, signal.SIGTERM)
    if _gone(name, wait):
        return f"{name} closed"
    for pid in running().get(name, []):
        _kill(pid)
    if _gone(name, 2.0):
        return f"{name} did not quit within {wait:g} s (stuck?) and was killed; unsaved changes are lost"
    return f"{name} did not quit within {wait:g} s and could not be killed"


def open_url(url: str, h: hypr.Hyprland | None = None) -> str:
    """Open a link in the browser panel (Chromium), and slide the panel in."""
    url = url.strip()
    if not re.match(r"^(https?|file)://", url, re.IGNORECASE):
        # Anything else with a scheme (javascript:, chrome:) or that Chromium would read as a flag.
        if not url or url.startswith("-") or re.match(r"^[a-z][a-z0-9+.-]*:(?!\d)", url, re.IGNORECASE):
            raise ValueError(f"not a web address: {url!r}")
        url = "https://" + url
    h = _hypr(h)
    if not h.available:
        return f"{NO_HYPRLAND}; not opening {url}"
    cmd = hypr.panel_command("browser")
    if shutil.which(cmd[0]) is None:
        return f"{cmd[0]} is not installed; not opening {url}"
    try:
        has_window = any(c.get("workspace", {}).get("name") == "special:browser" for c in h.clients())
    except (OSError, RuntimeError, ValueError):
        has_window = False
    # A running Chromium hands the URL to its window as a new tab; otherwise this starts it.
    # Not as our child: closing a stuck app kills its children, and the browser is shared.
    subprocess.run(["setsid", "-f", *cmd, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=False)
    if has_window:
        h.panel("browser", show=True)
    else:
        # The panel's window rule puts the new window into special:browser; show it now.
        _dispatch(h, 'hl.dsp.focus({ workspace = "special:browser" })')
    return f"opened {url} in the browser panel"
