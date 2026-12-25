"""The disk's recovery key, from the installer until the person says they saved it.

The installer keeps it in /var/log/bombadil/recovery-key (root only, inside the encrypted disk). /var/log is
its own subvolume, so no restore point ever holds the key and no undo brings it back. Run with sudo:

  bombadil-recovery-key status   {"encrypted": true, "pending": true}
  bombadil-recovery-key show     {"key": "...", "qr": ["1011...", ...]}, or {} when there is none to show
  bombadil-recovery-key saved    the person has it: the file is deleted
  bombadil-recovery-key new      a fresh recovery key (the old one stops working), then as `show`

The key never goes on a command line, into a log or into an error message: it is read from a file, given to
qrencode on standard input and printed on standard output for the one caller that draws the card.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

KEY_PATTERN = re.compile(r"(?:[a-z]{8}-){7}[a-z]{8}")


class Paths:
    def __init__(self, root: str | os.PathLike | None = None):
        root = Path(root or os.environ.get("BOMBADIL_KEY_ROOT", "/"))
        self.key = root / "var/log/bombadil/recovery-key"
        self.old_key = root / "var/lib/bombadil/recovery-key"   # where an earlier installer put it
        self.crypttab = root / "etc/crypttab"
        self.keyfile = root / "etc/cryptsetup-keys.d/root.key"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    kw.setdefault("capture_output", True)
    kw.setdefault("text", True)
    return subprocess.run(cmd, check=False, **kw)


class RecoveryKey:
    def __init__(self, paths: Paths | None = None, runner=run):
        self.p = paths or Paths()
        self.run = runner

    def disk(self) -> str:
        """The encrypted disk the system is on, as /etc/crypttab names it; "" when it is not encrypted."""
        try:
            lines = self.p.crypttab.read_text().splitlines()
        except OSError:
            return ""
        for line in lines:
            fields = line.split()
            if len(fields) >= 2 and fields[0] == "root" and fields[1].startswith("UUID="):
                return f"/dev/disk/by-uuid/{fields[1][5:]}"
        return ""

    def read(self) -> str:
        """The key not yet saved, or "". One an earlier installer left in the system's own folder is moved
        out of it, so that no restore point taken from now on holds it."""
        if not self.p.key.is_file() and self.p.old_key.is_file():
            try:
                self._write(self.p.old_key.read_text().strip())
                self.p.old_key.unlink()
            except OSError:
                pass
        for path in (self.p.key, self.p.old_key):
            try:
                found = KEY_PATTERN.search(path.read_text())
            except (OSError, UnicodeError):
                continue
            if found:
                return found.group(0)
        return ""

    def _write(self, key: str) -> None:
        self.p.key.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(self.p.key.parent, 0o700)
        tmp = self.p.key.with_name(".recovery-key.new")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(key + "\n")
        os.replace(tmp, self.p.key)

    def status(self) -> dict:
        return {"encrypted": bool(self.disk()), "pending": bool(self.read())}

    def qr(self, key: str) -> list[str]:
        """The key as the rows of a QR code, "1" for a dark square; [] when qrencode is missing."""
        try:
            r = self.run(["qrencode", "-t", "ASCII", "-m", "0", "-o", "-"], input=key)
        except OSError:
            return []
        if r.returncode != 0:
            return []
        # qrencode's ASCII picture has two characters for each square.
        return ["".join("1" if line[i] == "#" else "0" for i in range(0, len(line), 2))
                for line in r.stdout.splitlines() if line]

    def show(self) -> dict:
        key = self.read()
        return {"key": key, "qr": self.qr(key)} if key else {}

    def saved(self) -> None:
        for path in (self.p.key, self.p.old_key):
            path.unlink(missing_ok=True)

    def new(self) -> dict:
        """A new recovery key in place of the old one. The initramfs's own key opens the disk for this, so no
        password is asked for. Raises RuntimeError with a plain line when it cannot be done."""
        disk = self.disk()
        if not disk:
            raise RuntimeError("This disk is not encrypted, so there is no recovery key.")
        if not self.p.keyfile.is_file():
            raise RuntimeError("The disk's key file is missing, so a new recovery key cannot be made.")
        r = self.run(["systemd-cryptenroll", f"--unlock-key-file={self.p.keyfile}", "--wipe-slot=recovery",
                      "--recovery-key", disk])
        found = KEY_PATTERN.search(r.stdout or "")
        if r.returncode != 0 or not found:
            why = (r.stderr or "").strip().splitlines()
            raise RuntimeError("A new recovery key could not be made" + (f": {why[-1][:120]}" if why else "."))
        self._write(found.group(0))
        self.p.old_key.unlink(missing_ok=True)
        return self.show()


COMMANDS = ("status", "show", "saved", "new")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in COMMANDS:
        print(f"usage: bombadil-recovery-key {' | '.join(COMMANDS)}", file=sys.stderr)
        return 2
    keys = RecoveryKey()
    try:
        if args[0] == "status":
            print(json.dumps(keys.status()))
        elif args[0] == "show":
            print(json.dumps(keys.show()))
        elif args[0] == "saved":
            keys.saved()
        else:
            print(json.dumps(keys.new()))
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1
    except PermissionError:
        print("Run this with sudo.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
