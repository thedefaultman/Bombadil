"""Put the user's own files back the way they were before a turn, without losing anything newer.

/home is in no system restore point, so what a turn changed there is undone file by file. A turn has two restore
points of /home, taken before and after it (snapper's "pre" and "post"). A file is put back only while it is still
exactly as the turn left it. Anything changed since then, by the user, an app or a later turn, stays and is named.
Putting back therefore loses nothing: what it replaces or removes is what the "after" restore point holds, and
"redo" copies it back from there.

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
from pathlib import Path
from typing import NamedTuple

HOME = Path("/home")
SNAPSHOTS = HOME / ".snapshots"
_FICLONE = 0x40049409
TMP_PREFIX = ".bombadil-undo-"

# Paths here are from /home, "<user>/Documents/a.txt". These are from the user's folder, and are never put back:
# what programs keep for themselves, sign-ins, secrets, and the folders that are subvolumes of their own.
SKIP_TREES = (".cache", ".local/state", ".local/share/bombadil", ".claude", ".codex", ".local/share/claude",
              ".config/chromium", ".config/google-chrome", ".mozilla", ".thunderbird", ".local/share/keyrings",
              ".pki", ".gnupg", "Projects")
SKIP_FILES = (".claude.json", ".claude.json.backup", ".local/share/recently-used.xbel", ".Xauthority",
              ".ICEauthority", ".bash_history", ".zsh_history", ".python_history", ".node_repl_history", ".lesshst",
              ".viminfo", ".psql_history", ".sqlite_history", ".wget-hsts",
              ".bombadil/memory.md")   # what Bombadil learned: undo takes back its own lines there
# Inside a hidden folder (not in Documents and the like, where a database may be the user's own work).
HIDDEN_DIRS = frozenset({
    "Cache", "Caches", "cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache",
    "ShaderCache", "CachedData", "CachedExtensions", "CachedProfilesData", "logs", "Crashpad", "Crash Reports",
    "IndexedDB", "Local Storage", "Session Storage", "Service Worker", "blob_storage", "databases", "WebStorage",
    "shared_proto_db", "leveldb"})
HIDDEN_FILES = ("*.sqlite", "*.sqlite3", "*.db", "*.ldb", "*-wal", "*-shm", "*-journal", "*.lock", "*.pid", "*.log",
                "*.sock", "*~", "*.sw?", "*.tmp", "lock", "LOCK", "Singleton*")
# SQLite keeps what it has not yet written into the file beside it: the two go back together or not at all.
SIDECARS = ("-wal", "-journal")


def skipped(rel: str, is_dir: bool = False) -> bool:
    """Is `rel` one of the things undo never touches?"""
    parts = rel.split("/")[1:]
    if not parts:
        return False
    inner = "/".join(parts)
    if "__pycache__" in parts or inner in SKIP_FILES:
        return True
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
    return not is_dir and any(fnmatch.fnmatchcase(parts[-1], pattern) for pattern in HIDDEN_FILES)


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
            except OSError:
                if nxt is not None:
                    os.close(nxt)
                os.close(fd)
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

    def __init__(self, want: Tree, expect: Tree, live: Tree):
        self.want, self.expect, self.live = want, expect, live
        self.written: list[str] = []
        self.removed: list[str] = []
        self.folders: set[str] = set()      # those in `written` and `removed` that are folders
        self.left: dict[str, str] = {}
        self.failed: dict[str, str] = {}

    def release(self) -> None:
        for tree in (self.want, self.expect, self.live):
            tree.release()

    def remove(self, rel: str) -> bool:
        """Take away what the turn made. False when it has to stay."""
        now = self.live.entry(rel)
        if now is None:
            return True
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
                os.unlink(now.name, dir_fd=now.fd)
        except OSError as e:
            if e.errno in (errno.ENOTEMPTY, errno.EEXIST):
                self.left[rel] = "it holds other files now"
            else:
                self.failed[rel] = e.strerror or str(e)
            return False
        self.removed.append(rel)
        return True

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
        was = self.want.entry(rel)
        if was is None:
            return
        try:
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
        inside = {"/".join(p.split("/")[:i]) for p in done for i in range(1, p.count("/") + 1)}
        return {"written": self.written, "removed": self.removed,
                # What to tell of: the files, and a folder only when nothing in it is told of.
                "files": [p for p in done if p not in self.folders or p not in inside],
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


def _databases(rels: list[str], want: Tree, expect: Tree, live: Tree) -> dict[str, str]:
    """The paths to leave because the database they are part of changed since."""
    groups: dict[str, list[str]] = {}
    for rel in rels:
        base = next((rel[:-len(s)] for s in SIDECARS if rel.endswith(s)), rel)
        groups.setdefault(base, []).append(rel)
    out = {}
    for base, members in groups.items():
        every = [base] + [base + s for s in SIDECARS]
        if not any(t.entry(p) for t in (want, expect, live) for p in every[1:]):
            continue
        if any(not _same(live.entry(p), expect.entry(p)) and not _same(live.entry(p), want.entry(p))
               for p in every):
            out.update(dict.fromkeys(members, "changed since"))
        for tree in (want, expect, live):
            tree.release()
    return out


def put(want: int, expect: int, paths: list[str] | None = None, leave=(), home: Path = HOME,
        snapshots: Path = SNAPSHOTS) -> dict:
    """Put back, as restore point `want` has them, the things that are still as `expect` has them: every
    difference between the two, or just `paths`. `leave` names paths to keep as they are anyway (one ending in "/"
    is a folder, with all in it)."""
    trees = [_snapshot_tree(snapshots, want)]
    try:
        trees.append(_snapshot_tree(snapshots, expect))
        trees.append(Tree(home))
        run = _Put(*trees)
        if paths is None:
            paths = _differences(run.want, run.expect)
        leave = set(leave)
        trees_left = tuple(p for p in leave if p.endswith("/"))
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
            else:
                plan[rel] = now is not None and _kind(now) != _kind(was)
            run.release()
        for rel, why in _databases(list(plan), run.want, run.expect, run.live).items():
            del plan[rel]
            run.left[rel] = why
        gone, stays = set(), set()
        for rel in sorted((r for r, first in plan.items() if first), key=lambda r: r.count("/"), reverse=True):
            (gone if run.remove(rel) else stays).add(rel)
            run.release()
        for rel in sorted((r for r in plan if r not in stays), key=lambda r: (r.count("/"), r)):
            run.write(rel, rel in gone)
            run.release()
        return run.report()
    finally:
        for tree in trees:
            tree.close()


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
