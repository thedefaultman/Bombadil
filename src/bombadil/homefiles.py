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
    if any(part in HIDDEN_DIRS for part in folders):
        return True
    name = _base(parts[-1])     # a log or journal goes the way of its database
    return not is_dir and any(fnmatch.fnmatchcase(name, pattern) for pattern in HIDDEN_FILES)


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


def _snapshot_tree(snapshots: Path, number: int) -> Tree:
    return Tree(snapshots / str(int(number)) / "snapshot")


def changes(pre: int, post: int, home: Path = HOME, snapshots: Path = SNAPSHOTS) -> list[dict]:
    """What changed between two restore points, and what became of it since: "restorable" (still as it was left),
    "back" (already as it was before) or "changed" (changed again since)."""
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
        return out
    finally:
        for tree in trees:
            tree.close()


def _valid(rel) -> bool:
    return (isinstance(rel, str) and bool(rel) and not rel.startswith("/") and "\0" not in rel
            and all(part not in ("", ".", "..") for part in rel.split("/")))


class _Put:
    """One run of putting back: what was done, what was left alone, and why."""

    def __init__(self, want: Tree, expect: Tree, live: Tree, home: Path):
        self.want, self.expect, self.live = want, expect, live
        self.home = home
        self.written: list[str] = []
        self.removed: list[str] = []
        self.folders: set[str] = set()      # those in `written` and `removed` that are folders
        self.within: set[str] = set()       # what went to the Trash inside a folder that went whole
        self.trashed: list[str] = []        # those in `removed` that are in the Trash now
        self.left: dict[str, str] = {}
        self.failed: dict[str, str] = {}
        self._trashes: dict[str, tuple[int, int]] = {}      # user -> the files and info folders of their Trash

    def close(self) -> None:
        for fds in self._trashes.values():
            for fd in fds:
                os.close(fd)
        self._trashes.clear()

    def release(self) -> None:
        for tree in (self.want, self.expect, self.live):
            tree.release()

    def keeps(self, rel: str) -> bool:
        """What is never taken away: what is in the Trash already (and the folders on the way to it), and the objects
        of a git repository that was there before (a branch made since may need them; ones nothing needs do no
        harm)."""
        parts = rel.split("/")
        if parts[1:4] == TRASH or parts[1:] == TRASH[:len(parts) - 1]:
            return True
        if ".git" not in parts:
            return False
        git = parts.index(".git")
        return parts[git + 1:git + 2] == ["objects"] and _is_dir(self.want.entry("/".join(parts[:git + 1])))

    def remove(self, rel: str) -> bool:
        """Take away what the turn made: a file or a link into the Trash, a folder once it is empty. False when it has
        to stay."""
        now = self.live.entry(rel)
        if now is None:
            return True
        if self.keeps(rel):
            return False
        if not _same(now, self.expect.entry(rel)):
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

    def _trash(self, rel: str, now: Entry) -> None:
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
            if _lstat(files, name) is not None:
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
            return
        raise OSError(errno.EEXIST, "the Trash has too many files of this name")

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
            expected = None if removed else self.expect.entry(rel)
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
            elif _kind(was) == stat.S_IFLNK:
                self._write_link(was, fd, name, now is None)
            else:
                if not self._write_file(was, fd, name, expected):
                    self.left[rel] = "changed since"
                    return
            self.written.append(rel)
        except FileExistsError:
            self.left[rel] = "changed since"
        except OSError as e:
            self.failed[rel] = e.strerror or str(e)

    @staticmethod
    def _write_link(was: Entry, fd: int, name: str, new: bool) -> None:
        target = os.readlink(was.name, dir_fd=was.fd)
        made = name if new else TMP_PREFIX + secrets.token_hex(6)
        os.symlink(target, made, dir_fd=fd)
        os.chown(made, was.st.st_uid, was.st.st_gid, dir_fd=fd, follow_symlinks=False)
        if not new:
            os.replace(made, name, src_dir_fd=fd, dst_dir_fd=fd)

    def _write_file(self, was: Entry, fd: int, name: str, expected: Entry | None) -> bool:
        """A copy of the old file beside it, then one rename. False if it changed while the copy was made."""
        tmp = TMP_PREFIX + secrets.token_hex(6)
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
                os.utime(out, ns=(was.st.st_atime_ns, was.st.st_mtime_ns))
            finally:
                os.close(src)
            st = _lstat(fd, name)
            now = None if st is None else Entry(st, fd, name)
            if not _same(now, expected):
                return False
            if now is None:
                os.link(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)    # never over a file made just now
            else:
                os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
            return True
        finally:
            os.close(out)
            try:
                os.unlink(tmp, dir_fd=fd)
            except FileNotFoundError:
                pass

    def report(self) -> dict:
        done = self.written + [p for p in self.removed if p not in set(self.written)]
        told = [p for p in done if p not in self.within]
        inside = {"/".join(p.split("/")[:i]) for p in told for i in range(1, p.count("/") + 1)}
        return {"written": self.written, "removed": self.removed, "trashed": self.trashed,
                # What to tell of: the files, and a folder only when nothing in it is told of.
                "files": [p for p in told if p not in self.folders or p not in inside],
                "left": self.left, "failed": self.failed}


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
        if any(t.entry(p) for t in (run.want, run.expect, run.live) for p in every[1:]):
            why = next((run.left[p] for p in every if p in run.left), None)
            if why is None and any(not _same(run.live.entry(p), run.expect.entry(p))
                                   and not _same(run.live.entry(p), run.want.entry(p)) for p in every):
                why = "changed since"
            if why is not None:
                out.update(dict.fromkeys(members, why))
        run.release()
    return out


def _untouched(run: _Put, rel: str, busy: set) -> list[str] | None:
    """Every path inside folder `rel`, when the live one is exactly as the turn left it: nothing added, changed or
    taken out, no volume of its own and nothing held open for writing. None otherwise."""
    now, after = run.live.entry(rel), run.expect.entry(rel)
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


def put(want: int, expect: int, paths: list[str] | None = None, leave=(), home: Path = HOME,
        snapshots: Path = SNAPSHOTS) -> dict:
    """Put back, as restore point `want` has them, the things that are still as `expect` has them: every
    difference between the two, or just `paths`. `leave` names paths to keep as they are anyway (one ending in "/"
    is a folder, with all in it)."""
    trees = [_snapshot_tree(snapshots, want)]
    run = None
    try:
        trees.append(_snapshot_tree(snapshots, expect))
        trees.append(Tree(home))
        run = _Put(*trees, home=home)
        if paths is None:
            paths = _differences(run.want, run.expect)
        leave = set(leave)
        trees_left = tuple(p for p in leave if p.endswith("/"))
        busy = _being_written()
        plan: dict[str, bool] = {}      # path -> what is there now goes first (it is another kind, or nothing was)
        for rel in sorted({p for p in paths if _valid(p)}):
            was, after, now = run.want.entry(rel), run.expect.entry(rel), run.live.entry(rel)
            folder = _is_dir(was) or _is_dir(after) or _is_dir(now)
            if skipped(rel, folder) or not (_plain(was) and _plain(after)) or _same(now, was):
                pass
            elif rel in leave or (rel + "/").startswith(trees_left):
                run.left[rel] = "someone else wrote it during the turn"
            elif not _same(now, after):
                run.left[rel] = "changed since"
            elif now is not None and (now.st.st_dev, now.st.st_ino) in busy:
                run.left[rel] = "a program has it open"
            else:
                plan[rel] = now is not None and _kind(now) != _kind(was)
            run.release()
        for rel, why in _databases(list(plan), run).items():
            del plan[rel]
            run.left[rel] = why
        gone, stays = set(), set()
        # Folders the turn made go whole, the outermost first; anything else one by one, the deepest first.
        for rel in sorted((r for r, first in plan.items() if first), key=lambda r: r.count("/")):
            if rel in gone or run.want.entry(rel) is not None or run.keeps(rel):
                run.release()
                continue
            if not any(p == rel or p.startswith(rel + "/") for p in run.left):
                inside = _attempt(run, rel, lambda r: _untouched(run, r, busy))
                if inside is not None and _attempt(run, rel, lambda r, found=inside: run.remove_whole(r, found)):
                    gone.add(rel)
                    gone.update(inside)
            run.release()
        for rel in sorted((r for r, first in plan.items() if first and r not in gone),
                          key=lambda r: r.count("/"), reverse=True):
            (gone if _attempt(run, rel, run.remove) else stays).add(rel)
            run.release()
        for rel in sorted((r for r in plan if r not in stays and r not in run.within),
                          key=lambda r: (r.count("/"), r)):
            _attempt(run, rel, lambda r: run.write(r, r in gone))
            run.release()
        return run.report()
    finally:
        if run is not None:
            run.close()
        for tree in trees:
            tree.close()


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
    two = sub.add_parser("put", help="put back what is still as EXPECT left it, as WANT has it")
    two.add_argument("want", type=int)
    two.add_argument("expect", type=int)
    args = parser.parse_args(argv)
    snapshots = args.snapshots or args.home / ".snapshots"
    try:
        if args.command == "changes":
            out = changes(args.pre, args.post, args.home, snapshots)
        else:
            asked = json.loads(sys.stdin.read() or "{}")
            out = put(args.want, args.expect, asked.get("paths"), asked.get("leave") or (), args.home, snapshots)
    except (OSError, ValueError) as e:
        print(f"bombadil-home-files: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out))
    return 0
