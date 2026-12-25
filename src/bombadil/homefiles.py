"""Put the user's own files back the way they were before a turn, without losing anything newer.

/home is in no system restore point, so what a turn changed there is undone file by file. A turn has two restore
points of /home, taken before and after it (snapper's "pre" and "post"). A file is put back only while it is still
exactly as the turn left it. Anything changed since then, by the user, an app or a later turn, stays and is named.
Putting back therefore loses nothing: what it replaces is what the "after" restore point holds, so "redo" copies it
back from there, and what it takes away is moved into the user's Trash, never deleted.

It runs as root (bombadil-home-files, through sudo) because snapper keeps /home/.snapshots for root. Every path is
walked one folder at a time without following symlinks, in the live home and in both restore points, and a folder
that is a subvolume or a mount of its own is never entered or removed.

docs/architecture/home-undo.md has the whole design.
"""

import argparse
import errno
import fcntl
import fnmatch
import json
import os
import secrets
import stat
import sys
import time
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

HOME = Path("/home")
SNAPSHOTS = HOME / ".snapshots"
_FICLONE = 0x40049409
TMP_PREFIX = ".bombadil-undo-"

TRASH = [".local", "share", "Trash"]        # the user's own, from their folder
# A folder that cannot be opened for one of these is "not there" (or not ours to enter). Any other error, such as too
# many open files or a failing disk, stops the run: it must never pass for a missing folder.
_NOT_THERE = (errno.ENOENT, errno.ENOTDIR, errno.ELOOP, errno.EXDEV, errno.EACCES, errno.EPERM)

# Paths here are from /home, "<user>/Documents/a.txt". These are from the user's folder, and are never put back:
# what programs keep for themselves, sign-ins, secrets, and the folders that are subvolumes of their own.
SKIP_TREES = (".cache", ".local/state", ".local/share/bombadil", ".claude", ".codex", ".local/share/claude",
              ".config/chromium", ".config/google-chrome", ".mozilla", ".thunderbird", ".local/share/keyrings",
              ".pki", ".gnupg", "Projects")
SKIP_FILES = (".claude.json", ".claude.json.backup", ".local/share/recently-used.xbel", ".Xauthority",
              ".ICEauthority", ".bash_history", ".zsh_history", ".python_history", ".node_repl_history", ".lesshst",
              ".viminfo", ".psql_history", ".sqlite_history", ".wget-hsts",
              ".bombadil/memory.md")   # what Bombadil learned: undo takes back its own lines there
SKIP_NAMES = ("__pycache__", "node_modules")    # anywhere: the programs that made them make them again
# Inside a hidden folder (not in Documents and the like, where a database may be the user's own work).
HIDDEN_DIRS = frozenset({
    "Cache", "Caches", "cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache",
    "ShaderCache", "CachedData", "CachedExtensions", "CachedProfilesData", "logs", "Crashpad", "Crash Reports",
    "IndexedDB", "Local Storage", "Session Storage", "Service Worker", "blob_storage", "databases", "WebStorage",
    "shared_proto_db", "leveldb"})
HIDDEN_FILES = ("*.sqlite", "*.sqlite3", "*.db", "*.vscdb", "*.ldb", "*.lock", "*.pid", "*.log", "*.sock", "*~",
                "*.sw?", "*.tmp", "lock", "LOCK", "Singleton*")
# SQLite keeps what it has not yet written into the file beside it: the two go back together or not at all.
SIDECARS = ("-wal", "-journal")
# What undo does not compare, yet must not lose from sight: a folder holding any of it that is older than the turn
# was moved there, and is not taken away (an app's data is counted too).
DATABASES = ("*.sqlite", "*.sqlite3", "*.db", "*.ldb", "*.vscdb")

HAS_DATA = "it holds data undo does not move"
REPOSITORY = "it is a git repository with newer changes"
MOVED = "it was moved from a place undo does not change"


def _base(path: str) -> str:
    """The database a log or journal belongs to; any other path as it is."""
    return next((path[:-len(s)] for s in SIDECARS if path.endswith(s)), path)


def skipped(rel: str, is_dir: bool = False) -> bool:
    """Is `rel` one of the things undo never touches?"""
    parts = rel.split("/")[1:]
    if not parts:
        return False
    inner = "/".join(parts)
    if any(part in SKIP_NAMES for part in parts) or inner in SKIP_FILES:
        return True
    if not is_dir and parts[-1].endswith("-shm"):
        return True     # SQLite's shared memory: made again from the log, and wrong if put back beside another
    if any(inner == tree or inner.startswith(tree + "/") for tree in SKIP_TREES):
        return True
    if len(parts) >= 3 and parts[0] == "Apps" and parts[2] == "data":
        return True     # an app's own data, which undo never takes back
    if len(parts) > 3 and parts[:3] == [".config", "systemd", "user"] and parts[-1].startswith("bombadil-"):
        return True     # promises and watchers: "undo" stops those itself (autopilot)
    hidden = next((i for i, part in enumerate(parts) if part.startswith(".")), None)
    if hidden is None or inner.startswith(".local/share/Trash/"):
        return False
    folders = parts[hidden:] if is_dir else parts[hidden:-1]
    # Inside a git repository (.git, or a bare one named *.git) nothing is a cache: a branch can be called "cache" or
    # "logs". Only its lock files are left.
    git = next((i for i, part in enumerate(folders) if part == ".git" or part.endswith(".git")), None)
    if any(part in HIDDEN_DIRS for part in folders[:git]):
        return True
    if git is not None:
        return not is_dir and parts[-1].endswith(".lock")
    name = _base(parts[-1])     # a log or journal goes the way of its database
    return not is_dir and any(fnmatch.fnmatchcase(name, pattern) for pattern in HIDDEN_FILES)


def _shared_folder(rel: str) -> bool:
    """Is `rel` a folder that Bombadil itself puts things in, which undo never takes back: the units of promises and
    watchers, and what it has learned? One the turn made stays. What agentd put there while the turn ran is not the
    turn's, and a folder taken whole would take it along. The turn's own files in it still go."""
    parts = rel.split("/")[1:]
    if parts in ([".config"], [".bombadil"]):
        return True
    return parts[:2] == [".config", "systemd"] and (len(parts) <= 3 or parts[-1].endswith((".wants", ".requires")))


def _data(rel: str) -> bool:
    """A file that holds something of the user's own that undo does not compare: an app's data, or a database kept
    in a hidden folder. A cache's are not counted."""
    parts = rel.split("/")[1:]
    if any("cache" in part.lower() for part in parts[:-1]):
        return False
    if len(parts) > 3 and parts[0] == "Apps" and parts[2] == "data":
        return True
    return skipped(rel) and any(fnmatch.fnmatchcase(_base(parts[-1]), pattern) for pattern in DATABASES)


class Entry(NamedTuple):
    st: os.stat_result
    fd: int             # the folder it is in
    name: str


def _open_dir(name, dir_fd: int | None = None) -> int:
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)


def _lstat(dir_fd: int | None, name: str) -> os.stat_result | None:
    if dir_fd is None:
        return None
    try:
        return os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except (FileNotFoundError, NotADirectoryError):
        return None


class Tree:
    """The home, or one restore point of it, as a folder held open."""

    def __init__(self, path: Path):
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self._open: list[int] = []

    def close(self) -> None:
        self.release()
        os.close(self.fd)

    def release(self) -> None:
        """Close the folders that `entry` opened."""
        for fd in self._open:
            os.close(fd)
        self._open.clear()

    def parent(self, rel: str) -> tuple[int | None, str]:
        """The open folder `rel` is in, and its name there; no folder when one on the way is missing, is not a
        folder (a symlink is not followed) or is another volume."""
        parts = rel.split("/")
        fd = os.dup(self.fd)
        for part in parts[:-1]:
            nxt = None
            try:
                nxt = _open_dir(part, fd)
                if os.fstat(nxt).st_dev != os.fstat(fd).st_dev:
                    raise OSError(errno.EXDEV, "another volume")
            except OSError as e:
                if nxt is not None:
                    os.close(nxt)
                os.close(fd)
                if e.errno not in _NOT_THERE:
                    raise
                return None, parts[-1]
            os.close(fd)
            fd = nxt
        self._open.append(fd)
        return fd, parts[-1]

    def entry(self, rel: str) -> Entry | None:
        fd, name = self.parent(rel)
        st = _lstat(fd, name)
        return None if st is None else Entry(st, fd, name)


def _ino(entry: Entry) -> int:
    """The number a file or folder keeps in every restore point, and through a rename (btrfs)."""
    return entry.st.st_ino


def _kind(entry: Entry | None) -> int:
    return 0 if entry is None else stat.S_IFMT(entry.st.st_mode)


def _is_dir(entry: Entry | None) -> bool:
    return _kind(entry) == stat.S_IFDIR


def _plain(entry: Entry | None) -> bool:
    """Something that can be put back: a file, a folder, a symlink, or nothing. A socket, a pipe, a device, and
    the empty folder a restore point shows where a subvolume of its own is, are not."""
    if entry is None:
        return True
    if _is_dir(entry):
        return entry.st.st_ino != 2
    return _kind(entry) in (stat.S_IFREG, stat.S_IFLNK)


def _content(entry: Entry) -> int:
    return os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=entry.fd)


def _same(a: Entry | None, b: Entry | None) -> bool:
    """The same thing: kind, owner, permissions and content (or the target of a link). Times and extended
    attributes alone are not a change, and a folder's contents are compared one by one, not here."""
    if a is None or b is None:
        return a is None and b is None
    if (a.st.st_mode, a.st.st_uid, a.st.st_gid) != (b.st.st_mode, b.st.st_uid, b.st.st_gid):
        return False
    if _is_dir(a):
        return True
    if _kind(a) == stat.S_IFLNK:
        return os.readlink(a.name, dir_fd=a.fd) == os.readlink(b.name, dir_fd=b.fd)
    if _kind(a) != stat.S_IFREG or a.st.st_size != b.st.st_size:
        return False
    # The same file, untouched: btrfs keeps its number in a restore point, and ctime moves with every write.
    if (a.st.st_ino, a.st.st_mtime_ns, a.st.st_ctime_ns) == (b.st.st_ino, b.st.st_mtime_ns, b.st.st_ctime_ns):
        return True
    fa = _content(a)
    try:
        fb = _content(b)
        try:
            with open(fa, "rb", closefd=False) as ra, open(fb, "rb", closefd=False) as rb:
                while True:
                    x, y = ra.read(1 << 20), rb.read(1 << 20)
                    if x != y:
                        return False
                    if not x:
                        return True
        finally:
            os.close(fb)
    finally:
        os.close(fa)


def _differences(a: Tree, b: Tree) -> list[str]:
    """What is not the same in two restore points, as paths from /home."""
    out: list[str] = []

    def walk(afd: int | None, bfd: int | None, prefix: str) -> None:
        names = set(os.listdir(afd) if afd is not None else ()) | set(os.listdir(bfd) if bfd is not None else ())
        for name in sorted(names):
            if (not prefix and name in (".snapshots", "lost+found")) or name.startswith(TMP_PREFIX):
                continue
            rel = prefix + name
            sa, sb = _lstat(afd, name), _lstat(bfd, name)
            ea = None if sa is None else Entry(sa, afd, name)
            eb = None if sb is None else Entry(sb, bfd, name)
            folder = _is_dir(ea) or _is_dir(eb)
            if not (_plain(ea) and _plain(eb)) or skipped(rel, folder):
                continue
            if not _same(ea, eb):
                out.append(rel)
            if folder:
                inner_a = _open_dir(name, afd) if _is_dir(ea) else None
                inner_b = _open_dir(name, bfd) if _is_dir(eb) else None
                try:
                    walk(inner_a, inner_b, rel + "/")
                finally:
                    for fd in (inner_a, inner_b):
                        if fd is not None:
                            os.close(fd)

    walk(a.fd, b.fd, "")
    return out


def _kept_numbers(tree: Tree) -> frozenset[int]:
    """The numbers of what undo never takes back, as restore point `tree` has it: sign-ins, keys, what programs keep,
    the data of apps, and two folders down. btrfs keeps a number through a rename, so one found somewhere else was
    moved there, not made."""
    out: set[int] = set()

    def walk(dir_fd: int, name: str, depth: int) -> None:
        st = _lstat(dir_fd, name)
        if st is None:
            return
        entry = Entry(st, dir_fd, name)
        if not _plain(entry):       # a socket, or where a volume of its own is
            return
        out.add(_ino(entry))
        if depth and _is_dir(entry):
            try:
                fd = _open_dir(name, dir_fd)
            except OSError as e:
                if e.errno not in _NOT_THERE:
                    raise
                return
            try:
                for child in os.listdir(fd):
                    walk(fd, child, depth - 1)
            finally:
                os.close(fd)

    for user in os.listdir(tree.fd):
        roots = [t for t in (*SKIP_TREES, *SKIP_FILES) if t != ".cache"]    # a moved cache is no loss
        apps = tree.entry(f"{user}/Apps")
        if _is_dir(apps):
            fd = _open_dir(apps.name, apps.fd)
            try:
                roots += [f"Apps/{name}/data" for name in os.listdir(fd)]
            finally:
                os.close(fd)
        for rel in roots:
            fd, name = tree.parent(f"{user}/{rel}")
            if fd is not None:
                walk(fd, name, 2)
            tree.release()
    return frozenset(out)


def _mapped(rel: str, moves: dict[str, str]) -> str:
    """`rel`, with the longest folder of `moves` that it is in swapped for what that one became."""
    best = max((old for old in moves if rel == old or rel.startswith(old + "/")), key=len, default=None)
    return rel if best is None else moves[best] + rel[len(best):]


def _snapshot_tree(snapshots: Path, number: int) -> Tree:
    return Tree(snapshots / str(int(number)) / "snapshot")


def changes(pre: int, post: int, home: Path = HOME, snapshots: Path = SNAPSHOTS, whole: bool = False) -> list[dict]:
    """What changed between two restore points, and what became of it since: "restorable" (still as it was left),
    "back" (already as it was before) or "changed" (changed again since). `whole`: also everything in a folder made
    between them that is not there now, what is not compared too: an undo takes such a folder away in one piece."""
    trees = [_snapshot_tree(snapshots, pre)]
    try:
        trees.append(_snapshot_tree(snapshots, post))
        trees.append(Tree(home))
        before, after, live = trees
        out = []
        for rel in _differences(before, after):
            w, e, now = before.entry(rel), after.entry(rel), live.entry(rel)
            state = "back" if _same(now, w) else "restorable" if _same(now, e) else "changed"
            out.append({"path": rel, "state": state, "dir": _is_dir(w) or _is_dir(e)})
            for tree in trees:
                tree.release()
        if whole:
            known = {row["path"] for row in out}
            for folder in [row["path"] for row in out if row["dir"]]:
                if before.entry(folder) is None and _is_dir(after.entry(folder)):
                    for rel, is_dir in _inside(after, folder):
                        if rel not in known and live.entry(rel) is None:
                            known.add(rel)
                            out.append({"path": rel, "state": "back", "dir": is_dir})
                        live.release()
                for tree in trees:
                    tree.release()
        return out
    finally:
        for tree in trees:
            tree.close()


def _inside(tree: Tree, rel: str) -> list[tuple[str, bool]]:
    """(path, is it a folder) of everything under the folder `rel` of a restore point, no link followed."""
    out: list[tuple[str, bool]] = []

    def walk(fd: int, prefix: str) -> None:
        for name in sorted(os.listdir(fd)):
            st = _lstat(fd, name)
            if st is None or name.startswith(TMP_PREFIX):
                continue
            entry = Entry(st, fd, name)
            if not _plain(entry):
                continue
            out.append((prefix + name, _is_dir(entry)))
            if _is_dir(entry):
                inner = _open_dir(name, fd)
                try:
                    walk(inner, prefix + name + "/")
                finally:
                    os.close(inner)

    parent, name = tree.parent(rel)
    if parent is not None:
        top = _open_dir(name, parent)
        try:
            walk(top, rel + "/")
        finally:
            os.close(top)
    return out


def _valid(rel) -> bool:
    return (isinstance(rel, str) and bool(rel) and not rel.startswith("/") and "\0" not in rel
            and all(part not in ("", ".", "..") for part in rel.split("/")))


class _Put:
    """One run of putting back: what was done, what was left alone, and why."""

    def __init__(self, want: Tree, expect: Tree, live: Tree, home: Path, since: float | None = None):
        self.want, self.expect, self.live = want, expect, live
        self.home = home
        self.since = since                  # when the turn began, if known
        self.moves: dict[str, str] = {}     # where a folder the turn moved was found -> where it is back now
        self._repos: dict[tuple[bool, str], bool] = {}
        self._kept: frozenset[int] | None = None
        self.staged: dict[str, tuple[int, str]] = {}    # path -> (its folder, the copy waiting beside it)
        self.written: list[str] = []
        self.removed: list[str] = []
        self.folders: set[str] = set()      # those in `written` and `removed` that are folders
        self.within: set[str] = set()       # what went to the Trash inside a folder that went whole
        self.trashed: list[str] = []        # those in `removed` that are in the Trash now
        self.left: dict[str, str] = {}
        self.failed: dict[str, str] = {}
        self._trashes: dict[str, tuple[int, int]] = {}      # user -> the files and info folders of their Trash

    def close(self) -> None:
        for fd, tmp in self.staged.values():
            _unlink(tmp, fd)
            os.close(fd)
        self.staged.clear()
        for fds in self._trashes.values():
            for fd in fds:
                os.close(fd)
        self._trashes.clear()

    def release(self) -> None:
        for tree in (self.want, self.expect, self.live):
            tree.release()

    def after(self, rel: str) -> Entry | None:
        """What the turn left at `rel` (looked up where it left it, for what is in a folder it had moved)."""
        return self.expect.entry(_mapped(rel, {back: found for found, back in self.moves.items()}))

    def there(self, rel: str) -> str:
        """Where what the turn left at `rel` is now, once the folders it had moved are back."""
        return _mapped(rel, self.moves)

    def moved_here(self, entry: Entry) -> bool:
        """Is this something undo never takes back, moved to where it is now?"""
        if self._kept is None:
            self._kept = _kept_numbers(self.want)
        return _ino(entry) in self._kept

    def _is_repo(self, tree: Tree, rel: str) -> bool:
        """Is `rel` a git repository's own folder (.git, a bare repository, a submodule's, a worktree's), told by what
        is in it?"""
        key = (tree is self.want, rel)
        if key not in self._repos:
            def file(name: str) -> bool:
                entry = tree.entry(f"{rel}/{name}")
                return entry is not None and stat.S_ISREG(entry.st.st_mode)

            self._repos[key] = file("HEAD") and (file("commondir") or (
                _is_dir(tree.entry(rel + "/objects")) and _is_dir(tree.entry(rel + "/refs"))))
        return self._repos[key]

    def worktree_link(self, admin: str) -> str:
        """The .git file of the worktree whose own folder in a repository is `admin`, or "" when it is none."""
        entry = self.live.entry(admin + "/gitdir")
        if entry is None or not stat.S_ISREG(entry.st.st_mode):
            return ""
        fd = _content(entry)
        try:
            named = os.fsdecode(os.read(fd, 4096).split(b"\n", 1)[0])
        finally:
            os.close(fd)
        rel = os.path.relpath(os.path.normpath(named), self.home) if os.path.isabs(named) else ""
        user = admin.split("/", 1)[0]
        return rel if _valid(rel) and rel.startswith(user + "/") and rel.endswith("/.git") else ""

    def repository(self, rel: str) -> tuple[str, bool] | None:
        """The repository folder `rel` is inside, and whether it was there before the turn."""
        parts = rel.split("/")
        for depth in range(len(parts) - 1, 1, -1):
            folder = "/".join(parts[:depth])
            had = self._is_repo(self.want, folder)
            if had or self._is_repo(self.live, folder):
                return folder, had
        return None

    def keeps(self, rel: str) -> bool:
        """What is never taken away: what is in the Trash already (and the folders on the way to it), and the objects
        of a git repository that was there before (a branch made since may need them; ones nothing needs do no
        harm)."""
        parts = rel.split("/")
        if parts[1:4] == TRASH or parts[1:] == TRASH[:len(parts) - 1]:
            return True
        repo = self.repository(rel)
        return bool(repo and repo[1] and rel[len(repo[0]) + 1:].split("/", 1)[0] in ("objects", "lfs"))

    def move_back(self, was: str, at: str, found: str) -> bool:
        """Rename a folder the turn moved (to `found`; it is at `at` now) to where it was: everything in it goes
        along, what undo does not compare and what has been added since too. Nothing is copied or taken away."""
        fd, name = self._folder_for(was)
        src_fd, src = self.live.parent(at)
        if fd is None or src_fd is None or _lstat(fd, name) is not None:
            return False
        os.rename(src, name, src_dir_fd=src_fd, dst_dir_fd=fd)
        self.moves[found] = was
        self.folders.update((was, found))
        self.written.append(was)
        self.removed.append(found)      # "redo" moves it again
        self.within.add(found)          # one move to tell of, by where it is now
        parts = at.split("/")
        if parts[1:5] == [*TRASH, "files"] and len(parts) == 6:
            self._forget_trashed(parts[0], parts[5])
        return True

    def _forget_trashed(self, user: str, name: str) -> None:
        """The turn had trashed the folder that just moved back: the Trash's record of it goes, if it is the turn's."""
        record = "/".join([user, *TRASH, "info", name + ".trashinfo"])
        now = self.live.entry(record)
        if now is not None and self.want.entry(record) is None and _same(now, self.expect.entry(record)):
            os.unlink(now.name, dir_fd=now.fd)
            self.removed.append(record)
            self.within.add(record)

    def must_stay(self, rel: str) -> str:
        """Why folder `rel`, which the turn made, is not to be taken away, or "": it is, or holds, something undo does
        not compare that was moved there."""
        now = self.live.entry(rel)
        if not _is_dir(now):
            return ""
        if self.moved_here(now):
            return MOVED

        def walk(name: str, dir_fd: int, prefix: str) -> str:
            fd = _open_dir(name, dir_fd)
            try:
                if os.fstat(fd).st_dev != os.fstat(dir_fd).st_dev:
                    return ""
                for child in os.listdir(fd):
                    st = os.stat(child, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISDIR(st.st_mode):
                        if child not in SKIP_NAMES and (why := walk(child, fd, f"{prefix}{child}/")):
                            return why
                    elif _data(prefix + child) and (self.since is None or st.st_mtime < self.since):
                        return HAS_DATA
                    if self.moved_here(Entry(st, fd, child)):
                        return MOVED
                return ""
            finally:
                os.close(fd)

        return walk(now.name, now.fd, rel + "/")

    def remove(self, rel: str) -> bool:
        """Take away what the turn made: a file or a link into the Trash, a folder once it is empty. False when it has
        to stay."""
        now = self.live.entry(rel)
        if now is None:
            return True
        if self.keeps(rel):
            return False
        if self.moved_here(now):
            self.left[rel] = MOVED
            return False
        if not _same(now, self.after(rel)):
            self.left[rel] = "changed since"
            return False
        try:
            if _is_dir(now):
                if now.st.st_dev != os.fstat(now.fd).st_dev:
                    self.left[rel] = "it is a volume of its own now"
                    return False
                os.rmdir(now.name, dir_fd=now.fd)
                self.folders.add(rel)
            else:
                self._trash(rel, now)
        except OSError as e:
            if e.errno in (errno.ENOTEMPTY, errno.EEXIST) and _is_dir(now):
                self.left[rel] = "it holds other files now"
            else:
                self.failed[rel] = e.strerror or str(e)
            return False
        self.removed.append(rel)
        if rel not in self.folders:
            self.trashed.append(rel)
        return True

    def remove_whole(self, rel: str, inside: list[str]) -> bool:
        """A folder the turn made that is still exactly as it left it goes to the Trash in one piece."""
        now = self.live.entry(rel)
        try:
            self._trash(rel, now)
        except OSError as e:
            self.failed[rel] = e.strerror or str(e)
            return False
        self.folders.add(rel)
        self.removed.append(rel)
        self.removed.extend(inside)     # each of them, so "redo" can bring them back
        self.trashed.append(rel)
        self.within.update(inside)
        return True

    def _trash(self, rel: str, now: Entry) -> str:
        """Move `rel` into its owner's Trash, as the freedesktop.org Trash specification says, under a name of its
        own: a file manager can put it back where it was."""
        user = rel.split("/", 1)[0]
        files, info = self._trash_folders(user)
        owner = os.stat(user, dir_fd=self.live.fd, follow_symlinks=False)
        stem, ext = os.path.splitext(now.name)
        stem = os.fsdecode(os.fsencode(stem)[:150])
        ext = ext if len(os.fsencode(ext)) <= 40 else ""
        record = ("[Trash Info]\n"
                  f"Path={quote(os.fsencode(self.home / rel))}\n"
                  f"DeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n").encode()
        for n in range(1, 10000):
            name = stem + ext if n == 1 else f"{stem} {n}{ext}"
            # Not a name the Trash had before the turn: that entry may be about to come back.
            if _lstat(files, name) is not None or any(
                    self.want.entry("/".join([user, *TRASH, part])) is not None
                    for part in (f"files/{name}", f"info/{name}.trashinfo")):
                continue
            try:
                out = os.open(name + ".trashinfo", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                              | os.O_CLOEXEC, 0o600, dir_fd=info)
            except FileExistsError:
                continue
            try:
                os.write(out, record)
                os.fchown(out, owner.st_uid, owner.st_gid)
                if _is_dir(now):
                    os.rename(now.name, name, src_dir_fd=now.fd, dst_dir_fd=files)
                else:       # link, then unlink: never over what is there
                    os.link(now.name, name, src_dir_fd=now.fd, dst_dir_fd=files, follow_symlinks=False)
                    os.unlink(now.name, dir_fd=now.fd)
            except OSError as e:
                os.unlink(name + ".trashinfo", dir_fd=info)
                raise OSError(e.errno, f"it could not be moved to the Trash ({e.strerror})") from e
            finally:
                os.close(out)
            return name
        raise OSError(errno.EEXIST, "the Trash has too many files of this name")

    def _out_of_trash(self, rel: str, name: str) -> None:
        """Take back what `_trash` has just moved there."""
        files, info = self._trash_folders(rel.split("/", 1)[0])
        fd, target = self.live.parent(rel)
        os.link(name, target, src_dir_fd=files, dst_dir_fd=fd, follow_symlinks=False)
        os.unlink(name, dir_fd=files)
        os.unlink(name + ".trashinfo", dir_fd=info)

    def _trash_folders(self, user: str) -> tuple[int, int]:
        """The open files/ and info/ folders of the user's Trash, made as theirs when missing. No link is followed."""
        if user in self._trashes:
            return self._trashes[user]
        fd = _open_dir(user, self.live.fd)
        owner = os.fstat(fd)

        def enter(parent: int, name: str) -> int:
            try:
                os.mkdir(name, 0o700, dir_fd=parent)
                os.chown(name, owner.st_uid, owner.st_gid, dir_fd=parent, follow_symlinks=False)
            except FileExistsError:
                pass
            return _open_dir(name, parent)

        try:
            for part in TRASH:
                nxt = enter(fd, part)
                os.close(fd)
                fd = nxt
            files = enter(fd, "files")
            try:
                info = enter(fd, "info")
            except OSError:
                os.close(files)
                raise
        finally:
            os.close(fd)
        self._trashes[user] = (files, info)
        return files, info

    def _folder_for(self, rel: str) -> tuple[int | None, str]:
        """The live folder `rel` belongs in, made (as `want` has it) when it has gone."""
        parts = rel.split("/")
        for depth in range(1, len(parts)):
            upto = "/".join(parts[:depth])
            fd, name = self.live.parent(upto)
            if fd is None:
                break
            if _lstat(fd, name) is None:
                was = self.want.entry(upto)
                if not _is_dir(was):
                    break
                self._make_folder(upto, was, fd, name)
        return self.live.parent(rel)

    def _make_folder(self, rel: str, was: Entry, fd: int, name: str) -> None:
        os.mkdir(name, 0o700, dir_fd=fd)
        self._own(fd, name, was)
        self.folders.add(rel)
        self.written.append(rel)

    @staticmethod
    def _own(fd: int, name: str, was: Entry) -> None:
        """Give a folder the owner and permissions it had."""
        inner = _open_dir(name, fd)
        try:
            os.fchown(inner, was.st.st_uid, was.st.st_gid)
            os.fchmod(inner, stat.S_IMODE(was.st.st_mode))
        finally:
            os.close(inner)

    def stage(self, rel: str) -> bool:
        """Copy what goes back at `rel` beside what is there now, which is another kind of thing and goes first: if
        the copy cannot be made, the turn's version is not taken away."""
        was, now = self.want.entry(rel), self.live.entry(rel)
        if was is not None and not _is_dir(was) and now is not None:
            fd = os.dup(now.fd)
            try:
                self.staged[rel] = (fd, self._copy_beside(was, fd, now.name, self.after(rel)))
            except OSError:
                os.close(fd)
                raise
        return True

    def write(self, rel: str, removed: bool) -> None:
        """Make `rel` what it was. `removed`: the turn's version has just been taken away."""
        try:
            was = self.want.entry(rel)
            if was is None:
                return
            fd, name = self._folder_for(rel)
            if fd is None:
                self.left[rel] = "its folder is not there any more"
                return
            st = _lstat(fd, name)
            now = None if st is None else Entry(st, fd, name)
            expected = None if removed else self.after(rel)
            if now is None and expected is not None and _kind(expected) != _kind(was):
                expected = None     # it was taken away to make room, by a run that stopped half way
            if _same(now, was):
                return      # a folder made on the way here
            if not _same(now, expected):
                self.left[rel] = "changed since"
                return
            if _is_dir(was):
                if now is None:
                    self._make_folder(rel, was, fd, name)
                    return
                if now.st.st_dev != os.fstat(fd).st_dev:
                    self.left[rel] = "it is a volume of its own now"
                    return
                self._own(fd, name, was)
                self.folders.add(rel)
            elif rel in self.staged and now is None and expected is None:
                folder, tmp = self.staged[rel]
                os.link(tmp, name, src_dir_fd=folder, dst_dir_fd=fd, follow_symlinks=False)
            elif not self._write_file(was, fd, name, expected):
                self.left[rel] = "changed since"
                return
            self.written.append(rel)
        except FileExistsError:
            self.left[rel] = "changed since"
        except OSError as e:
            self.failed[rel] = e.strerror or str(e)

    def _write_file(self, was: Entry, fd: int, name: str, expected: Entry | None) -> bool:
        """A copy of the old file (or link) beside it, then one rename. False if it changed while the copy was
        made."""
        tmp = self._copy_beside(was, fd, name, expected)
        try:
            st = _lstat(fd, name)
            if not _same(None if st is None else Entry(st, fd, name), expected):
                return False
            if st is None:
                os.link(tmp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)   # never over a file made just now
            else:
                os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
            return True
        finally:
            _unlink(tmp, fd)

    def _copy_beside(self, was: Entry, fd: int, name: str, expected: Entry | None) -> str:
        """`was` as a new file or link in folder `fd`, under a name of undo's own."""
        tmp = TMP_PREFIX + secrets.token_hex(6)
        if _kind(was) == stat.S_IFLNK:
            os.symlink(os.readlink(was.name, dir_fd=was.fd), tmp, dir_fd=fd)
            os.chown(tmp, was.st.st_uid, was.st.st_gid, dir_fd=fd, follow_symlinks=False)
            return tmp
        out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
        try:
            src = _content(was)
            try:
                _copy(src, out)
                os.fchown(out, was.st.st_uid, was.st.st_gid)
                os.fchmod(out, stat.S_IMODE(was.st.st_mode))
                for key in os.listxattr(src):
                    try:
                        os.setxattr(out, key, os.getxattr(src, key))
                    except OSError:
                        pass
                st = _lstat(fd, name)
                if st is not None and stat.S_ISREG(st.st_mode) and _kind(expected) == stat.S_IFREG:
                    _keep_attributes(Entry(st, fd, name), expected, out)
                os.utime(out, ns=(was.st.st_atime_ns, was.st.st_mtime_ns))
            finally:
                os.close(src)
        except OSError:
            _unlink(tmp, fd)
            raise
        finally:
            os.close(out)
        return tmp

    def together(self, members: list[str]) -> None:
        """A database and its log or journal change in one step: all of them, or none. Every copy is made before
        anything moves, and a step that fails takes the ones before it back."""
        staged: list[tuple] = []      # (rel, folder, name, copy, what is there now)
        trashed: list[tuple[str, str]] = []
        swapped: list[tuple] = []     # (folder, name, the name the old one is also held under)
        holding: list[tuple] = []     # (folder, that name)
        why, error = "", ""
        try:
            for rel in members:
                was, expected = self.want.entry(rel), self.after(rel)
                if not _same(self.live.entry(rel), expected):
                    why = "changed since"
                    break
                if was is not None:
                    fd, name = self._folder_for(rel)
                    if fd is None:
                        why = "its folder is not there any more"
                        break
                    staged.append((rel, fd, name, self._copy_beside(was, fd, name, expected), expected))
            if not why:
                for rel in members:
                    now = self.live.entry(rel)
                    if (self.want.entry(rel) is None and now is not None and not self.keeps(rel)
                            and not self.moved_here(now)):
                        trashed.append((rel, self._trash(rel, now)))
                for _rel, fd, name, tmp, expected in staged:
                    st = _lstat(fd, name)
                    if not _same(None if st is None else Entry(st, fd, name), expected):
                        why = "changed since"
                        break
                    if st is None:
                        os.link(tmp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                        swapped.append((fd, name, None))
                    else:
                        held = TMP_PREFIX + secrets.token_hex(6)
                        os.link(name, held, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                        holding.append((fd, held))
                        os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
                        swapped.append((fd, name, held))
        except OSError as e:
            error = e.strerror or str(e)
        try:
            if why or error:
                for fd, name, held in reversed(swapped):
                    if held is not None:
                        os.replace(held, name, src_dir_fd=fd, dst_dir_fd=fd)
                    else:
                        _unlink(name, fd)
                for rel, name in reversed(trashed):
                    self._out_of_trash(rel, name)
                for rel in members:
                    if why:
                        self.left[rel] = why
                    else:
                        self.failed[rel] = error
                return
            self.written.extend(rel for rel, *_ in staged)
            self.removed.extend(rel for rel, _ in trashed)
            self.trashed.extend(rel for rel, _ in trashed)
        finally:
            for _rel, fd, _name, tmp, _expected in staged:
                _unlink(tmp, fd)
            for fd, held in holding:
                _unlink(held, fd)

    def report(self) -> dict:
        done = self.written + [p for p in self.removed if p not in set(self.written)]
        told = [p for p in done if p not in self.within]
        inside = {"/".join(p.split("/")[:i]) for p in told for i in range(1, p.count("/") + 1)}
        return {"written": self.written, "removed": self.removed, "trashed": self.trashed,
                # What to tell of: the files, and a folder only when nothing in it is told of.
                "files": [p for p in told if p not in self.folders or p not in inside],
                "left": self.left, "failed": self.failed}


def _unlink(name: str, dir_fd: int) -> None:
    try:
        os.unlink(name, dir_fd=dir_fd)
    except FileNotFoundError:
        pass


def _attributes(entry: Entry) -> dict[str, bytes]:
    """The user's own extended attributes (tags, comments). Bombadil's are the Brain's to write again."""
    fd = _content(entry)
    try:
        return {key: os.getxattr(fd, key) for key in os.listxattr(fd)
                if key.startswith("user.") and not key.startswith("user.bombadil.")}
    finally:
        os.close(fd)


def _keep_attributes(now: Entry, expected: Entry, out: int) -> None:
    """What was tagged or noted on the file since the turn goes onto the copy that takes its place."""
    try:
        live, then = _attributes(now), _attributes(expected)
    except OSError:
        return      # a filesystem without them
    for key, value in live.items():
        if then.get(key) != value:
            os.setxattr(out, key, value)
    for key in then.keys() - live.keys():
        try:
            os.removexattr(out, key)
        except OSError:
            pass


def _copy(src: int, dst: int) -> None:
    try:
        fcntl.ioctl(dst, _FICLONE, src)     # btrfs: the same blocks, no space, however big
        return
    except OSError:
        pass
    while chunk := os.read(src, 1 << 20):
        view = memoryview(chunk)
        while view:
            view = view[os.write(dst, view):]


def _being_written() -> set[tuple[int, int]]:
    """(device, inode) of every file some program has open for writing. Putting another file in its place would lose
    what that program writes next, so such a file is left. As root, this sees every program."""
    held = set()
    for proc in os.listdir("/proc"):
        if not proc.isdigit():
            continue
        try:
            fds = os.listdir(f"/proc/{proc}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                with open(f"/proc/{proc}/fdinfo/{fd}") as f:
                    flags = next(int(line.split()[1], 8) for line in f if line.startswith("flags:"))
                if flags & os.O_ACCMODE:
                    st = os.stat(f"/proc/{proc}/fd/{fd}")
                    if stat.S_ISREG(st.st_mode):
                        held.add((st.st_dev, st.st_ino))
            except (OSError, ValueError, IndexError, StopIteration):
                continue
    return held


def _databases(rels: list[str], run: _Put) -> dict[str, str]:
    """The paths to leave because of the database they are part of: it and its log or journal go back together or not
    at all."""
    groups: dict[str, list[str]] = {}
    for rel in rels:
        groups.setdefault(_base(rel), []).append(rel)
    out = {}
    for base, members in groups.items():
        every = [base] + [base + s for s in SIDECARS]
        if any(look(p) for look in (run.want.entry, run.after, run.live.entry) for p in every[1:]):
            why = next((run.left[p] for p in every if p in run.left), None)
            if why is None and any(not _same(run.live.entry(p), run.after(p))
                                   and not _same(run.live.entry(p), run.want.entry(p)) for p in every):
                why = "changed since"
            if why is not None:
                out.update(dict.fromkeys(members, why))
        run.release()
    return out


def _untouched(run: _Put, rel: str, busy: set) -> list[str] | None:
    """Every path inside folder `rel`, when the live one is exactly as the turn left it: nothing added, changed or
    taken out, no volume of its own and nothing held open for writing. None otherwise."""
    now, after = run.live.entry(rel), run.after(rel)
    if not (_is_dir(now) and _is_dir(after) and _same(now, after) and now.st.st_dev == os.fstat(now.fd).st_dev):
        return None
    out: list[str] = []

    def walk(afd: int, bfd: int, prefix: str) -> bool:
        names = set(os.listdir(afd))
        if names != set(os.listdir(bfd)):
            return False
        for name in sorted(names):
            a = Entry(os.stat(name, dir_fd=afd, follow_symlinks=False), afd, name)
            b = Entry(os.stat(name, dir_fd=bfd, follow_symlinks=False), bfd, name)
            if not (_plain(a) and _same(a, b)) or (a.st.st_dev, a.st.st_ino) in busy:
                return False
            out.append(prefix + name)
            if _is_dir(a) and not inside(a, b, prefix + name + "/"):
                return False
        return True

    def inside(a: Entry, b: Entry, prefix: str) -> bool:
        afd = _open_dir(a.name, a.fd)
        try:
            if os.fstat(afd).st_dev != os.fstat(a.fd).st_dev:
                return False
            bfd = _open_dir(b.name, b.fd)
            try:
                return walk(afd, bfd, prefix)
            finally:
                os.close(bfd)
        finally:
            os.close(afd)

    return out if inside(now, after, rel + "/") else None


def _moved(run: _Put, paths: list[str], leave: set[str], trees_left: tuple[str, ...]) -> None:
    """Rename back the folders the turn moved and nothing has moved since, and note those renamed back already (by a
    run that did not finish). A folder is the same one when btrfs gives it the same number."""
    def yours(rel: str) -> bool:
        return rel in leave or (rel + "/").startswith(trees_left)

    gone: dict[int, str] = {}   # the number of a folder that was there before, and is not there now or is there again
    for rel in paths:
        was = run.want.entry(rel)
        if _is_dir(was) and _plain(was) and run.expect.entry(rel) is None:
            now = run.live.entry(rel)
            if now is None or (_is_dir(now) and _ino(now) == _ino(was)):
                gone[_ino(was)] = rel
        run.release()
    found: list[tuple[str, str]] = []       # (where it was, where the turn left it)
    for rel in paths:
        after = run.expect.entry(rel)
        if _is_dir(after) and _plain(after) and run.want.entry(rel) is None:
            back = gone.get(_ino(after))
            if back is not None and not (yours(rel) or yours(back) or skipped(rel, True) or skipped(back, True)):
                found.append((back, rel))
        run.release()
    # The outermost place first, so that the folder one goes back into is there again.
    for back, rel in sorted(found, key=lambda pair: (pair[0].count("/"), pair)):
        at = run.there(rel)         # where it is now, with the folders it is in back
        after, now = run.expect.entry(rel), run.live.entry(at)
        if at == back:
            pass                    # it went along with a folder it is in
        elif now is None:
            there = run.live.entry(back)
            if _is_dir(there) and _ino(there) == _ino(after):
                run.moves[rel] = back
        elif _is_dir(now) and _ino(now) == _ino(after) and now.st.st_dev == os.fstat(now.fd).st_dev:
            _attempt(run, back, lambda r, a=at, f=rel: run.move_back(r, a, f))
        run.release()


def put(want: int, expect: int, paths: list[str] | None = None, leave=(), home: Path = HOME,
        snapshots: Path = SNAPSHOTS, since: float | None = None, redo: bool = False) -> dict:
    """Put back, as restore point `want` has them, the things that are still as `expect` has them: every
    difference between the two, or just `paths`. `leave` names paths to keep as they are anyway (one ending in "/"
    is a folder, with all in it). `since` is when the turn began. `redo`: `paths` are what an undo moved, so all of
    them come back, what undo does not compare too (it went along in a folder that was moved whole).

    One run at a time: a run goes on if what asked for it dies, and the next one waits for it."""
    lock = _open_dir(str(home))
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _put_back(want, expect, paths, leave, home, snapshots, since, redo)
    finally:
        os.close(lock)


def _put_back(want: int, expect: int, paths, leave, home: Path, snapshots: Path, since: float | None,
              redo: bool) -> dict:
    trees = [_snapshot_tree(snapshots, want)]
    run = None
    try:
        trees.append(_snapshot_tree(snapshots, expect))
        trees.append(Tree(home))
        run = _Put(*trees, home=home, since=since)
        if paths is None:
            paths = _differences(run.want, run.expect)
        paths = sorted({p for p in paths if _valid(p)})
        leave = set(leave)
        trees_left = tuple(p for p in leave if p.endswith("/"))
        _moved(run, paths, leave, trees_left)
        if run.moves:
            paths = sorted({run.there(p) for p in paths})
            leave = {run.there(p) for p in leave}
            trees_left = tuple(p for p in leave if p.endswith("/"))
        renamed = _renamed(run, paths, leave) if leave else {}
        leave |= set(renamed.values())      # someone's file stays also where the turn renamed it to
        busy = _being_written()
        plan: dict[str, bool] = {}      # path -> what is there now goes first (it is another kind, or nothing was)
        for rel in paths:
            was, after, now = run.want.entry(rel), run.after(rel), run.live.entry(rel)
            folder = _is_dir(was) or _is_dir(after) or _is_dir(now)
            never = rel.endswith("-shm") if redo else skipped(rel, folder)
            never = never or (not redo and was is None and _is_dir(after) and _shared_folder(rel))
            if never or not (_plain(was) and _plain(after)) or _same(now, was):
                pass
            elif rel in renamed and now is None:
                pass                    # it is kept under its new name, and said so there
            elif rel in leave or (rel + "/").startswith(trees_left):
                gone = now is None and after is None
                run.left[rel] = "someone else wrote it during the turn" + (", and it is gone" if gone else "")
            elif not _same(now, after) and not (now is None and after is not None and _kind(after) != _kind(was)):
                run.left[rel] = "changed since"
            elif now is not None and (now.st.st_dev, now.st.st_ino) in busy:
                run.left[rel] = "a program has it open"
            else:
                plan[rel] = now is not None and _kind(now) != _kind(was)
            run.release()
        for rel, why in _databases(list(plan), run).items():
            del plan[rel]
            run.left[rel] = why
        _apply(run, plan, busy)
        return run.report()
    finally:
        if run is not None:
            run.close()
        for tree in trees:
            tree.close()


def _renamed(run: _Put, paths: list[str], leave: set[str]) -> dict[str, str]:
    """{old path: new path} of the files of `leave` that the second restore point has under another name, whatever is
    at the old one since. A file is the same one when btrfs gives it the same number."""
    new: dict[int, str] = {}
    for rel in paths:
        after = run.after(rel)
        if after is not None and stat.S_ISREG(after.st.st_mode) and run.want.entry(rel) is None:
            new[_ino(after)] = rel
        run.release()
    out = {}
    for rel in leave:
        if not _valid(rel):
            continue
        was = run.want.entry(rel)
        if was is not None and stat.S_ISREG(was.st.st_mode) and _ino(was) in new:
            out[rel] = new[_ino(was)]
        run.release()
    return out


def _keep(run: _Put, plan: dict[str, bool], folder: str, why: str) -> None:
    """Leave a folder and everything in it as it is."""
    for rel in [r for r in plan if r == folder or r.startswith(folder + "/")]:
        del plan[rel]
    run.left[folder] = why


def _apply(run: _Put, plan: dict[str, bool], busy: set) -> None:
    """Carry out the plan: folders the turn made that go whole, then files taken away, databases, folders taken
    away, and what comes back."""
    databases: dict[str, list[str]] = {}
    for rel in list(plan):
        base = _base(rel)
        entries = (run.want.entry, run.after, run.live.entry)
        folder = any(_is_dir(look(rel)) for look in entries)
        if not folder and any(look(base + s) for look in entries for s in SIDECARS):
            databases.setdefault(base, []).append(rel)
        run.release()
    # Repositories the turn made: whole, or not at all.
    made = set()
    for rel in list(plan):
        repo = run.repository(rel)
        if repo is not None and not repo[1]:
            made.add(repo[0])
        run.release()
    # A worktree goes with its folder in the repository, or both stay: the .git file alone is no repository.
    for repo in sorted(made):
        link = _attempt(run, repo, run.worktree_link)
        if link and link in plan:
            worktree = link.rsplit("/", 1)[0]
            if any(_attempt(run, r, lambda f: _untouched(run, f, busy)) is None for r in (repo, worktree)):
                del plan[link]
                run.left[link] = REPOSITORY
                _keep(run, plan, repo, REPOSITORY)
        run.release()
    together = {rel for members in databases.values() for rel in members}
    gone, stays = set(), set()
    # Folders the turn made go whole, the outermost first; anything else one by one, the deepest first.
    for rel in sorted((r for r, first in plan.items() if first), key=lambda r: r.count("/")):
        if (rel not in plan or rel in gone or any(rel.startswith(repo + "/") for repo in made)
                or run.want.entry(rel) is not None or run.keeps(rel)):
            run.release()
            continue
        why = _attempt(run, rel, run.must_stay)
        if why != "":               # it holds something that must stay, or that could not be told
            _keep(run, plan, rel, why or HAS_DATA)
        elif not any(p == rel or p.startswith(rel + "/") for p in run.left):
            inside = _attempt(run, rel, lambda r: _untouched(run, r, busy))
            if inside is not None and _attempt(run, rel, lambda r, found=inside: run.remove_whole(r, found)):
                gone.add(rel)
                gone.update(inside)
        run.release()
    for repo in sorted(made, key=lambda r: r.count("/")):
        if repo not in gone and any(r == repo or r.startswith(repo + "/") for r in plan):
            _keep(run, plan, repo, REPOSITORY)
    for rel in [r for r, first in plan.items() if first and r not in gone and r not in together]:
        if rel in plan and _attempt(run, rel, run.stage) is None:
            for inside in [r for r in plan if r == rel or r.startswith(rel + "/")]:
                del plan[inside]
        run.release()
    removals = sorted((r for r, first in plan.items() if first and r not in gone and r not in together),
                      key=lambda r: r.count("/"), reverse=True)
    for folders in (False, True):
        for rel in removals:
            if _is_dir(run.live.entry(rel)) is folders:
                (gone if _attempt(run, rel, run.remove) else stays).add(rel)
            run.release()
        if not folders:
            for members in databases.values():
                if all(r in plan and r not in gone for r in members):
                    _attempt(run, members[0], lambda _r, m=members: run.together(m))
                run.release()
    for rel in sorted((r for r in plan if r not in stays and r not in run.within and r not in together),
                      key=lambda r: (r.count("/"), r)):
        _attempt(run, rel, lambda r: run.write(r, r in gone))
        run.release()


def _attempt(run: _Put, rel: str, step):
    """One path's step: an error there is told of, and the rest of the run still happens and is reported."""
    try:
        return step(rel)
    except OSError as e:
        run.failed[rel] = e.strerror or str(e)
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bombadil-home-files", description=__doc__.split("\n\n")[0])
    parser.add_argument("--home", type=Path, default=HOME)
    parser.add_argument("--snapshots", type=Path, help="where the restore points are (HOME/.snapshots)")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("changes", help="what changed between restore points PRE and POST")
    one.add_argument("pre", type=int)
    one.add_argument("post", type=int)
    one.add_argument("--whole", action="store_true", help="also what is in a folder made between them and gone now")
    two = sub.add_parser("put", help="put back what is still as EXPECT left it, as WANT has it")
    two.add_argument("want", type=int)
    two.add_argument("expect", type=int)
    args = parser.parse_args(argv)
    snapshots = args.snapshots or args.home / ".snapshots"
    try:
        if args.command == "changes":
            out = changes(args.pre, args.post, args.home, snapshots, whole=args.whole)
        else:
            asked = json.loads(sys.stdin.read() or "{}")
            since = asked.get("since")
            out = put(args.want, args.expect, asked.get("paths"), asked.get("leave") or (), args.home, snapshots,
                      since=float(since) if isinstance(since, (int, float)) else None, redo=asked.get("redo") is True)
    except (OSError, ValueError) as e:
        print(f"bombadil-home-files: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out))
    return 0
