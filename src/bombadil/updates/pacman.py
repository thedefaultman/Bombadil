"""pacman's output, read one line at a time into one plain line of progress.

Verified against pacman 7.1 with `--noconfirm --noprogressbar` and `LC_ALL=C`, its output going to a pipe or a file:
there is no "(84/214)" counter then (only the progress bar of a terminal has one), so the count is kept here, against
the number in the "Packages (N)" line. That line lists every package the transaction takes, removals too.
"""

import re

# "Packages (3) a-1 b-2 ...", or with VerbosePkgLists a table that starts "Package (3)   Old Version ...".
_PACKAGES = re.compile(r"^Packages? \((\d+)\)\s")
_DOWNLOADING = re.compile(r"^ (\S+) downloading\.\.\.$")
_STEP = re.compile(r"^(upgrading|installing|removing|reinstalling|downgrading) (\S+?)\.\.\.$")
_HOOK = re.compile(r"^\(\s*(\d+)/(\d+)\)\s+(.*)$")
_PACNEW = re.compile(r"warning: (\S+) installed as (\S+\.pacnew)$")

VERBS = {"upgrading": "Updating", "installing": "Adding", "removing": "Removing", "reinstalling": "Updating",
         "downgrading": "Updating"}
# What a person would call a package, where its own name says little.
NAMES = {"linux": "the kernel", "linux-lts": "the kernel", "linux-zen": "the kernel", "linux-hardened": "the kernel",
         "linux-firmware": "the hardware's files", "bombadil": "Bombadil", "bombadil-keyring": "Bombadil's keys",
         "archlinux-keyring": "Arch's keys", "chromium": "Chromium", "thunderbird": "Thunderbird",
         "hyprland": "Hyprland", "mesa": "the graphics drivers", "systemd": "the system manager",
         "glibc": "the base library", "pipewire": "sound", "networkmanager": "networking", "snapper": "restore points",
         "grub": "the start menu", "amd-ucode": "the processor's fixes", "intel-ucode": "the processor's fixes",
         "nvidia-utils": "the NVIDIA drivers", "nvidia-open": "the NVIDIA drivers"}


def package_of(filename: str) -> str:
    """"linux-7.3.10.arch1-1-x86_64" -> "linux": the name is all but the version, the release and the arch."""
    parts = filename.rsplit("-", 3)
    return parts[0] if len(parts) == 4 else filename


class Progress:
    """Feed it pacman's lines; it says what to tell the person, or nothing."""

    def __init__(self, names: dict[str, str] | None = None):
        self.apps = names or {}      # package -> the name of the app it brings
        self.total = 0
        self.downloaded = 0
        self.done = 0
        self.phase = "start"         # start, download, verify, prepare, install, finish
        self.steps: list[tuple[str, str]] = []     # (verb, package), as they happened
        self.pacnew: list[str] = []
        self.doing = ""              # the hook or package pacman last named: what a failure after it belongs to

    def name(self, package: str) -> str:
        return self.apps.get(package) or NAMES.get(package) or package

    def installing(self) -> bool:
        """True from the moment stopping would leave the system half-changed: the hooks before the install already
        remove the files the hooks after it make again (the kernel image, for one)."""
        return self.phase in ("prepare", "install", "finish")

    def feed(self, line: str) -> str | None:
        line = line.rstrip("\r\n")
        if m := _PACNEW.search(line):
            self.pacnew.append(m[2])
            return None
        if m := _PACKAGES.match(line):
            self.total = int(m[1])
            return None
        if line == ":: Retrieving packages...":
            self.phase = "download"
            return None
        if m := _DOWNLOADING.match(line):
            if self.phase != "download":
                return None            # a database, not a package
            self.downloaded += 1
            of = f", {min(self.downloaded, self.total)} of {self.total}" if self.total else ""
            return f"Downloading {self.name(package_of(m[1]))}{of}"
        if line.startswith(("checking keyring", "checking package integrity")):
            if self.phase != "verify":
                self.phase = "verify"
                return "Checking what arrived"
            return None
        if line == ":: Running pre-transaction hooks...":
            self.phase = "prepare"
            return "Getting ready"
        if line == ":: Processing package changes...":
            self.phase = "install"
            return None
        if line == ":: Running post-transaction hooks...":
            self.phase = "finish"
            return "Finishing up"
        if m := _STEP.match(line):
            self.phase = "install"
            verb, package = m[1], m[2]
            self.doing = f"{VERBS[verb]} {self.name(package)}"
            self.done += 1
            self.steps.append((verb, package))
            total = max(self.total, self.done)
            of = f", {self.done} of {total}" if total > 1 else ""
            return f"{VERBS[verb]} {self.name(package)}{of}"
        if m := _HOOK.match(line):
            self.doing = m[3].rstrip(". ")
            if self.phase == "finish":
                return f"Finishing up, {m[1]} of {m[2]}"
            return None
        return None


# pacman's error, in the words a person gets. The first that is found wins.
_FAILURES = (
    ("unable to lock database", "Something else is installing"),
    ("conflicting files", "Two packages want the same file"),
    ("unresolvable package conflicts", "Two packages cannot both be installed"),
    ("conflicting dependencies", "Two packages cannot both be installed"),
    ("could not satisfy dependencies", "Something needs a version that this update takes away"),
    ("pgp signature", "A package's signature did not check out"),
    ("invalid or corrupted", "A package arrived damaged, or its signature did not check out"),
    ("required key missing", "A package is signed with a key this computer does not have yet"),
    ("signature", "A signature did not check out"),
    ("too full", "The disk is full"),
    ("no space left", "The disk is full"),
    ("failed to synchronize", "The package servers did not answer"),
    ("failed retrieving", "The package servers did not answer"),
    ("download library error", "The package servers did not answer"),
)


def failure_words(text: str) -> str:
    """What went wrong, from pacman's errors."""
    low = text.lower()
    for found, words in _FAILURES:
        if found in low:
            return words
    errors = [line.removeprefix("error: ").strip() for line in text.splitlines() if line.startswith("error: ")]
    return errors[0][:120] if errors else "pacman stopped with an error"
