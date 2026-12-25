"""Programs built from the Arch User Repository: newer versions, and the recipe read before it is built.

An AUR recipe is a shell script somebody else wrote, and it runs as the person. The update never builds one by
itself. The agent reads it first: `bombadil-update aur-diff NAME` shows the recipe, or what changed since the last one
that was built here, and `bombadil-update aur-build NAME COMMIT` builds exactly the commit that was read.
"""

import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from . import capture, load_state, save_state

RPC = "https://aur.archlinux.org/rpc/v5/info"
GIT = "https://aur.archlinux.org/{name}.git"
_NAME = re.compile(r"[a-z0-9@_+][a-z0-9@._+-]{0,120}")
_COMMIT = re.compile(r"[0-9a-f]{7,40}")
MAX_SHOWN = 30_000       # characters of a recipe or a diff that are printed


class AurError(Exception):
    """Something that cannot be done with a recipe, as one plain sentence."""


def foreign() -> dict[str, str]:
    """name -> version of the packages that no repository has (built here, mostly from the AUR)."""
    r = capture(["pacman", "-Qm"])
    if r.returncode != 0:
        return {}
    return {n: v for n, _, v in (line.partition(" ") for line in r.stdout.splitlines()) if n and v}


def _rpc(names: list[str], timeout: float) -> list[dict]:
    query = urllib.parse.urlencode([("arg[]", n) for n in names])
    rpc = os.environ.get("BOMBADIL_AUR_RPC") or RPC
    request = urllib.request.Request(f"{rpc}?{query}", headers={"User-Agent": "bombadil-update"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        data = json.loads(answer.read(2_000_000))
    return data.get("results") or []


def outdated(packages: dict[str, str] | None = None, timeout: float = 10) -> list[tuple[str, str, str]]:
    """(name, the version here, the version in the AUR) of what is older here. Nothing when it cannot be asked."""
    packages = foreign() if packages is None else packages
    if not packages:
        return []
    out = []
    names = sorted(packages)
    for start in range(0, len(names), 150):      # the server takes a limited address
        try:
            found = _rpc(names[start:start + 150], timeout)
        except (OSError, ValueError):
            return []
        for row in found:
            name, version = row.get("Name"), row.get("Version")
            if name in packages and isinstance(version, str) and _newer(version, packages[name]):
                out.append((name, packages[name], version))
    return out


def _newer(a: str, b: str) -> bool:
    r = capture(["vercmp", a, b])
    return r.returncode == 0 and r.stdout.strip() == "1"


def _cache(name: str) -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "bombadil" / "aur" / name


def _check_name(name: str) -> None:
    if not _NAME.fullmatch(name):
        raise AurError(f"“{name}” is not a package name.")


def _git(repo: Path, *args: str, timeout: float = 120) -> str:
    r = capture(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", *args], timeout=timeout,
            env={"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise AurError(f"git could not {args[0]}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''}")
    return r.stdout


def fetch(name: str) -> tuple[Path, str]:
    """The recipe's checkout, up to date, and the commit at its head."""
    _check_name(name)
    repo = _cache(name)
    if (repo / ".git").is_dir():
        _git(repo, "fetch", "--quiet", "origin")
    else:
        repo.parent.mkdir(parents=True, exist_ok=True)
        source = (os.environ.get("BOMBADIL_AUR_GIT") or GIT).format(name=name)
        r = capture(["git", "clone", "--quiet", source, str(repo)], timeout=120,
                env={"GIT_TERMINAL_PROMPT": "0"})
        if r.returncode != 0:
            raise AurError(f"The AUR has no recipe for {name}, or it could not be fetched.")
    head = _git(repo, "rev-parse", "origin/HEAD").strip()
    return repo, head


def diff(name: str) -> str:
    """What to read before building: the whole recipe the first time, what changed after that."""
    repo, head = fetch(name)
    reviewed = (load_state().get("aur") or {}).get(name)
    lines = [f"The AUR recipe for {name}, at commit {head}."]
    if reviewed and reviewed != head:
        lines.append(f"What changed since {reviewed[:12]}, which was built here:")
        # As text whatever it holds: one NUL byte in a comment would hide a whole file behind "Binary files differ".
        lines.append(_git(repo, "diff", "--no-color", "--text", "--no-textconv", "--no-ext-diff",
                          f"{reviewed}..{head}"))
    elif reviewed == head:
        lines.append("Nothing has changed since the one built here.")
    else:
        lines.append("Nothing of it has been built here before. Its files:")
        for f in _git(repo, "ls-tree", "-r", "--name-only", head).splitlines():
            if f == ".gitignore":
                continue
            lines.append(f"--- {f} ---")
            lines.append(_git(repo, "show", f"{head}:{f}"))
    text = "\n".join(lines)
    build_it = f"bombadil-update aur-build {name} {head}"
    if len(text) > MAX_SHOWN:
        return (text[:MAX_SHOWN] + f"\n[cut here: this is not all of it]\n\nRead the rest before building, each file whole "
                f"with: git -C {repo} show {head}:FILE\nOnly after reading all of it: {build_it}")
    return text + f"\n\nTo build exactly this: {build_it}"


def build(name: str, commit: str) -> int:
    """Build and install the recipe as it was at `commit`, which is what was read. Returns makepkg's exit code."""
    _check_name(name)
    if not _COMMIT.fullmatch(commit):
        raise AurError("Give the commit that aur-diff showed.")
    repo, _ = fetch(name)
    full = _git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").strip()
    _git(repo, "checkout", "--quiet", "--detach", full)
    _git(repo, "clean", "-xfdq")
    sys.stdout.flush()
    code = subprocess.run(["makepkg", "-si", "--noconfirm", "--needed"], cwd=repo, stdin=subprocess.DEVNULL, check=False).returncode
    if code == 0:
        state = load_state()
        state.setdefault("aur", {})[name] = full
        save_state(state)
    return code
