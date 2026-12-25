"""Printing and scanning as jobs: `bombadil-print` and `bombadil-scan` (the bombadil-printing skill).

Each runs as a job's command, so the desk shows it while it works and its x stops it. They tell the job table how far
they are in lines it reads (jobs.marked): `::note page 2 of 4` is what the row shows, `::said ...` is the closing line
of a job that went well, and `NN%` is the meter. Anything else is an ordinary line, and the last one is what a failed
job says.

Neither installs anything: a missing program is a plain line, and the agent installs it in its own turn, an amber
step with a restore point. Neither writes over a file.
"""

import argparse
import getpass
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import paths

CALL = 30            # seconds a print command may take to answer
DEVICES = 90         # seconds to find or ask a scanner
POLL = 1.0           # seconds between looks at a printer or a feeder
STUCK_AFTER = 30     # seconds of connecting before a printer is said to be out of reach
WAIT = 20            # seconds to put the next page on a flatbed
NOTE_MAX = 40        # a note is a few words beside a meter
IMAGES = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}
# What CUPS draws, told by the first bytes. Anything else that is not text it sends to the printer as it is, or refuses.
DRAWN = (b"%PDF", b"%!", b"\x89PNG", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*")
SIDES = {"one": "one-sided", "long": "two-sided-long-edge", "short": "two-sided-short-edge"}

# What a printer's state reasons mean, the first one that fits.
WHY = (("media-empty", "out of paper"), ("media-needed", "out of paper"), ("media-jam", "paper jam"),
       ("toner-empty", "out of toner"), ("marker-supply-empty", "out of ink"), ("cover-open", "a cover is open"),
       ("door-open", "a door is open"), ("paused", "the printer is paused"))

_QUERY = """{{
  OPERATION {operation}
  GROUP operation-attributes-tag
  ATTR charset attributes-charset utf-8
  ATTR language attributes-natural-language en
  ATTR uri {target} $uri
  ATTR name requesting-user-name {user}
  STATUS successful-ok
{display}}}
"""


class Problem(Exception):
    """Why the job cannot go on, in one plain line."""


class EmptyFeeder(Problem):
    """Nothing in the feeder: the pages may be on the glass."""


class Stopped(Exception):
    """The job was stopped: the desk's x, or systemd stopping the unit."""


def _stop(signum, frame):
    # Once is enough. systemd signals the whole unit again the moment the job's shell is gone, which would cut the
    # cancel at the printer short, and the children started from here on inherit that they are not to be stopped.
    for one in (signal.SIGTERM, signal.SIGINT):
        signal.signal(one, signal.SIG_IGN)
    raise Stopped


def say(line: str):
    print(line, flush=True)


def note(text: str):
    say(f"::note {text[:NOTE_MAX]}")


def said(text: str):
    say(f"::said {text}")


def run(argv: list[str], timeout: float = CALL) -> subprocess.CompletedProcess:
    """One command, its words in the C locale so that they can be read."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False,
                              stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except subprocess.TimeoutExpired:
        raise Problem(f"{Path(argv[0]).name} did not answer.") from None
    except OSError as e:
        raise Problem(f"{Path(argv[0]).name} could not be run: {e.strerror}.") from None


def need(programs: list[str], line: str):
    if any(shutil.which(p) is None for p in programs):
        raise Problem(line)


# -- printing --

def friendly(queue: str) -> str:
    return queue.replace("_", " ")


def seen() -> list[str]:
    """Every printer CUPS can name, the ones the network only advertises included."""
    return [x.strip() for x in run(["lpstat", "-e"]).stdout.splitlines() if x.strip()]


def temporary(queue: str, folder: Path) -> bool:
    """Whether a queue is one CUPS made by itself for a printer it saw on the network."""
    test = folder / "temporary.test"
    _query(test, "Get-Printer-Attributes", "printer-uri", ("printer-is-temporary",))
    return _attributes(f"ipp://localhost/printers/{queue}", test).get("printer-is-temporary") == "true"


def set_up(folder: Path) -> list[str]:
    """The printers somebody added to this computer."""
    queues = re.findall(r"^device for ([^:\s]+):", run(["lpstat", "-v"]).stdout, re.M)
    return [q for q in queues if not temporary(q, folder)]


def named(name: str, queues: list[str]) -> str:
    return next((q for q in queues if q.lower() == name.replace(" ", "_").lower()), "")


def choose_printer(name: str, folder: Path) -> str:
    """The printer to use. One that is only advertised on the network is used when it is named, never on a guess."""
    mine = set_up(folder)
    if name:
        match = named(name, mine) or named(name, seen())
        if not match:
            listed = ", ".join(map(friendly, mine)) or "none"
            raise Problem(f"There is no printer called {name}. Set up: {listed}.")
        return match
    m = re.search(r"system default destination: (\S+)", run(["lpstat", "-d"]).stdout)
    if m and m.group(1) in mine:
        return m.group(1)
    if len(mine) == 1:
        return mine[0]
    if mine:
        raise Problem("Say which printer: " + ", ".join(map(friendly, mine)) + ".")
    found = seen()
    if found:
        raise Problem("No printer is set up. On the network: " + ", ".join(map(friendly, found[:5]))
                      + ". Name one, or ask me to set it up.")
    raise Problem("No printer is set up. Ask me to set one up.")


def picked(ranges: str, pages: int) -> int:
    """How many of a document's pages "1-3,5" picks."""
    chosen: set[int] = set()
    for part in ranges.split(","):
        first, _, last = part.partition("-")
        chosen.update(range(max(1, int(first)), min(pages, int(last or first)) + 1))
    return len(chosen)


def pages_of(path: Path) -> int | None:
    """How many pages a file prints as, where that can be known before printing."""
    if path.suffix.lower() in IMAGES:
        return 1
    if path.suffix.lower() != ".pdf" or shutil.which("pdfinfo") is None:
        return None
    m = re.search(r"^Pages:\s*(\d+)", run(["pdfinfo", str(path)]).stdout, re.M)
    return int(m.group(1)) if m else None


def unreadable(path: Path) -> str:
    """Why a PDF cannot be printed, "" when it can be tried. CUPS takes one it cannot read and never finishes it."""
    if path.suffix.lower() != ".pdf" or shutil.which("pdfinfo") is None:
        return ""
    r = run(["pdfinfo", str(path)])
    if r.returncode == 0:
        return ""
    return "is locked with a password" if "Incorrect password" in r.stderr else "is damaged and cannot be read"


def undrawable(path: Path) -> bool:
    """A picture or a document CUPS cannot make pages of. A WEBP, a HEIC or a Word file would reach the printer byte
    for byte, and the job would call it printed."""
    if path.suffix.lower() == ".pdf":
        return False          # pdfinfo answers for those
    with path.open("rb") as f:
        head = f.read(8192)
    return b"\0" in head and not head.startswith(DRAWN)


def total_pages(files: list[Path], copies: int, ranges: str) -> int | None:
    counts = [pages_of(f) for f in files]
    if any(c is None for c in counts):
        return None
    if ranges:
        counts = [picked(ranges, c) for c in counts]
    return sum(counts) * copies


def _query(path: Path, operation: str, target: str, wanted: tuple[str, ...]) -> Path:
    """An ipptool test that asks for `wanted`."""
    display = "".join(f"  DISPLAY {w}\n" for w in wanted)
    path.write_text(_QUERY.format(operation=operation, target=target, user=getpass.getuser(), display=display),
                    encoding="utf-8")
    return path


def _attributes(uri: str, test: Path) -> dict[str, str]:
    r = run(["ipptool", "-t", uri, str(test)])
    return dict(re.findall(r"^\s+([a-zA-Z-]+) \([^)]*\) = (.*)$", r.stdout, re.M))


class Watch:
    """The one print job, as CUPS answers about it."""

    def __init__(self, printer: str, number: str, folder: Path):
        self.printer, self.number = printer, number
        self.job_test = _query(folder / "job.test", "Get-Job-Attributes", "job-uri",
                               ("job-state", "job-state-reasons", "job-printer-state-message",
                                "job-media-sheets-completed", "job-impressions-completed"))
        self.printer_test = _query(folder / "printer.test", "Get-Printer-Attributes", "printer-uri",
                                   ("printer-state-reasons",))

    def job(self) -> dict[str, str]:
        answer = _attributes(f"ipp://localhost/jobs/{self.number}", self.job_test)
        if "job-state" in answer:
            return answer
        # ipptool said nothing: whether CUPS still lists the job is the one thing left to ask.
        listed = run(["lpstat", "-W", "not-completed", "-o", self.printer]).stdout
        return {"job-state": "processing" if f"{self.printer}-{self.number} " in listed else "gone"}

    def reasons(self) -> str:
        return _attributes(f"ipp://localhost/printers/{self.printer}", self.printer_test) \
            .get("printer-state-reasons", "")


def why(reasons: str) -> str:
    """What the printer is waiting for, "" when nothing. A reason ending in "-report" is a remark, not a stop."""
    live = [r for r in reasons.split(",") if not r.strip().endswith("-report")]
    return next((words for key, words in WHY if any(key in r for r in live)), "")


def given_up(job: dict[str, str]) -> str:
    """Why CUPS will never finish a job that is still listed, "" when it may. The words are our own: what a filter
    says about a file is not repeated."""
    reasons = job.get("job-state-reasons", "")
    if "cups-held-for-authentication" in reasons:
        return "the printer asks for a password"
    if "job-completed-with-errors" not in reasons and "cups-filter-crashed" not in reasons:
        return ""
    if "encrypt" in job.get("job-printer-state-message", "").lower():
        return "the file is locked with a password"
    return "the file could not be printed"


def printed(copies: int, total: int | None, media: str, printer: str, sure: bool = True) -> str:
    """The closing line: "Printed 2 × A3 on Office MFP."."""
    if copies > 1:
        what = f"{copies} × {media}" if media else f"{copies} copies"
    else:
        sheet = f"{media} " if media else ""
        what = f"{total} {sheet}page{'s' if total != 1 else ''}" if total else (f"it on {media}" if media else "it")
    return f"{'Printed' if sure else 'Sent'} {what} {'on' if sure else 'to'} {friendly(printer)}."


def follow(watch: Watch, total: int | None, sleep=time.sleep, clock=time.monotonic) -> str:
    """Say how far the job is until CUPS is done with it. Returns its last state."""
    shown, connecting = "", None
    while True:
        job = watch.job()
        state = job.get("job-state", "")
        if state in ("completed", "gone"):
            return state
        if given_up(job):
            run(["cancel", f"{watch.printer}-{watch.number}"])
            raise Problem(f"{friendly(watch.printer)} could not print it: {given_up(job)}.")
        reasons = f"{job.get('job-state-reasons', '')},{watch.reasons()}"
        if state in ("canceled", "aborted"):
            raise Problem(f"{friendly(watch.printer)} stopped the job: {why(reasons) or 'it was cancelled'}.")
        done = 0
        for key in ("job-impressions-completed", "job-media-sheets-completed"):
            if job.get(key, "").isdigit():
                done = done or int(job[key])
        connecting = (connecting if connecting is not None else clock()) if "connecting-to-device" in reasons else None
        stuck = why(reasons)
        if stuck:
            text = f"waiting: {stuck}"
        elif connecting is not None and clock() - connecting >= STUCK_AFTER:
            text = "waiting: cannot reach it"
        elif done:
            text = f"page {min(done, total)} of {total}" if total else f"page {done}"
        else:
            text = f"sent to {friendly(watch.printer)}"
        if text != shown:
            shown = text
            note(text)
            if total and done:
                say(f"{text}, {min(99, done * 100 // total)}%")
        sleep(POLL)


def print_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bombadil-print", description="Print files, saying how many pages are done.")
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("-d", "--printer", default="", help="the printer's name; the default one without it")
    p.add_argument("-n", "--copies", type=int, default=1)
    p.add_argument("--media", default="", help="paper size, such as A3 or Letter")
    p.add_argument("--sides", choices=SIDES, default="", help="one-sided, or two-sided on the long or short edge")
    p.add_argument("--pages", default="", help="which pages, such as 1-3,5")
    return p


def print_job(argv: list[str]) -> int:
    args = print_parser().parse_args(argv)
    need(["lp", "lpstat", "ipptool", "cancel"], "Printing needs cups, which is not on this computer.")
    if not 1 <= args.copies <= 99:
        raise Problem("Print between 1 and 99 copies.")
    if args.pages and not re.fullmatch(r"\d+(-\d+)?(,\d+(-\d+)?)*", args.pages):
        raise Problem(f"Write the pages like 1-3,5, not {args.pages}.")
    for f in args.files:
        if not f.is_file():
            raise Problem(f"There is no file called {f.name}.")
    for f in args.files:
        if undrawable(f):
            raise Problem(f"{f.name} cannot be printed as it is: make a PDF of it first.")
        if why_not := unreadable(f):
            raise Problem(f"{f.name} {why_not}, so it cannot be printed.")
    total = total_pages(args.files, args.copies, args.pages)
    if args.pages and total == 0:
        raise Problem(f"The pages {args.pages} are not in this document.")
    with tempfile.TemporaryDirectory(prefix="bombadil-print-") as folder:
        return send(args, total, Path(folder))


def send(args: argparse.Namespace, total: int | None, folder: Path) -> int:
    """Give the files to the printer and stay with the job until CUPS is done with it."""
    printer = choose_printer(args.printer, folder)
    options = [["-o", f"media={args.media}"] if args.media else [],
               ["-o", f"sides={SIDES[args.sides]}"] if args.sides else [],
               ["-o", f"page-ranges={args.pages}"] if args.pages else []]
    r = run(["lp", "-d", printer, "-n", str(args.copies), *[x for o in options for x in o], "--",
             *map(str, args.files)])
    m = re.search(r"request id is (\S+)-(\d+) ", r.stdout)
    if r.returncode != 0 or not m:
        why_not = (r.stderr.strip().splitlines() or ["lp gave no job"])[-1].removeprefix("lp: ")
        raise Problem(f"{friendly(printer)} did not take it: {why_not}")
    queue, number = m.group(1), m.group(2)
    try:
        state = follow(Watch(queue, number, folder), total)
    except Stopped:
        run(["cancel", f"{queue}-{number}"])
        raise
    say("100%")
    said(printed(args.copies, total, args.media, printer, sure=state == "completed"))
    return 0


# -- scanning --

def scanners() -> list[str]:
    return [x.strip() for x in run(["scanimage", "-f", "%d%n"], DEVICES).stdout.splitlines() if x.strip()]


def choose_scanner(name: str) -> str:
    if name:
        return name
    found = [d for d in scanners() if not d.startswith("v4l:")]      # a webcam is not where paper is scanned
    if any(d.startswith("airscan:") for d in found):
        found = [d for d in found if not d.startswith("escl:")]    # the same network scanners, listed a second time
    if len(found) == 1:
        return found[0]
    if not found:
        raise Problem("No scanner was found. Is it on, and on this network?")
    raise Problem("Say which scanner with -d: " + ", ".join(found) + ".")


def sources(device: str) -> list[str]:
    """The places a scanner takes paper from: "Flatbed", "ADF", "Automatic Document Feeder"."""
    r = run(["scanimage", "-d", device, "-A"], DEVICES)
    if r.returncode != 0:
        lines = r.stderr.strip().splitlines() or [""]
        raise Problem(f"The scanner did not answer: {lines[-1].removeprefix('scanimage: ')}")
    m = re.search(r"^\s+--source\s+(.*?)\s*\[", r.stdout, re.M)
    return [s.strip() for s in m.group(1).split("|")] if m else []


def feeder(choices: list[str], duplex: bool) -> str:
    """The feeder's name among a scanner's sources, "" when it has none."""
    found = [c for c in choices if re.search(r"adf|feeder", c, re.I)]
    both = [c for c in found if "duplex" in c.lower()]
    plain = [c for c in found if "duplex" not in c.lower()]
    return (both or [""])[0] if duplex else (plain or found or [""])[0]


def free_name(path: Path) -> Path:
    """The name asked for, or the next one that is not taken: "Lease.pdf", "Lease (2).pdf"."""
    n, candidate = 1, path
    while os.path.lexists(candidate):
        n += 1
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
    return candidate


def place(made: Path, wanted: Path) -> Path:
    """Put the finished file at the name asked for, never over a file that is there."""
    while True:
        out = free_name(wanted)
        try:
            to = open(out, "xb")    # noqa: SIM115 - ours from here on, and taken away if it cannot be filled
        except FileExistsError:
            continue
        try:
            with to, open(made, "rb") as source:
                shutil.copyfileobj(source, to)
        except BaseException:
            out.unlink(missing_ok=True)
            raise
        return out


def scan_command(device: str, source: str, resolution: int, mode: str) -> list[str]:
    argv = ["scanimage", "-d", device, "--resolution", str(resolution), "--mode", mode, "--format=png"]
    return argv + (["--source", source] if source else [])


def refused(err: str) -> str:
    lines = [x for x in err.strip().splitlines() if x.startswith("scanimage:")] or err.strip().splitlines() or [""]
    return lines[-1].removeprefix("scanimage: ")


def from_feeder(command: list[str], folder: Path, asked: int | None, sleep=time.sleep) -> list[Path]:
    """Every page the feeder gives (or the first `asked`), saying each one as it arrives."""
    argv = command + [f"--batch={folder / 'page-%04d.png'}"] + ([f"--batch-count={asked}"] if asked else [])
    with open(folder / "scanimage.log", "w", encoding="utf-8") as log:
        process = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=log, stdin=subprocess.DEVNULL,
                                   env={**os.environ, "LC_ALL": "C.UTF-8"})
    try:
        seen = 0
        while True:
            done = process.poll() is not None
            pages = sorted(folder.glob("page-*.png"))
            if len(pages) > seen:
                seen = len(pages)
                note(f"page {seen} of {asked}" if asked else f"page {seen}")
                if asked:
                    say(f"{min(seen, asked) * 70 // asked}%")
            if done:
                break
            sleep(POLL)
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()
    err = (folder / "scanimage.log").read_text(encoding="utf-8", errors="replace")
    # A feeder that has run dry ends the batch with "out of documents" (7), which is the normal end once a page is in.
    # Anything else (a jam, an open cover) means pages are missing, and a part is not the document.
    if process.returncode not in (0, 7):
        after = f" after page {len(pages)}" if pages else ""
        raise Problem(f"The scanner stopped{after}: {refused(err)}. Nothing was saved.")
    if not pages:
        raise EmptyFeeder("The feeder is empty.")
    return pages


def from_flatbed(command: list[str], folder: Path, asked: int, wait: int, sleep=time.sleep) -> list[Path]:
    """One page at a time from the glass, with time between to put the next one on."""
    pages = []
    for n in range(1, asked + 1):
        if n > 1:
            for left in range(wait, 0, -1):
                note(f"page {n} on the glass: {left} s")
                sleep(1)
        if asked > 1:
            note(f"page {n} of {asked}")
        page = folder / f"page-{n:04d}.png"
        with open(page, "wb") as out, open(folder / "scanimage.log", "w", encoding="utf-8") as log:
            process = subprocess.Popen(command, stdout=out, stderr=log, stdin=subprocess.DEVNULL,
                                       env={**os.environ, "LC_ALL": "C.UTF-8"})
            try:
                process.wait()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
        if process.returncode != 0 or page.stat().st_size == 0:
            err = (folder / "scanimage.log").read_text(encoding="utf-8", errors="replace")
            raise Problem(f"The scanner stopped: {refused(err)}")
        pages.append(page)
        say(f"{n * 70 // asked}%")
    return pages


def searchable(pages: list[Path], folder: Path, lang: str) -> tuple[Path, bool]:
    """The pages as one PDF with the words found on them laid under the picture. Returns the file and whether any
    words were found."""
    listing = folder / "pages.txt"
    listing.write_text("".join(f"{p}\n" for p in pages), encoding="utf-8")
    note("making it searchable")
    say("75%")
    r = run(["tesseract", str(listing), str(folder / "made"), "-l", lang, "pdf"], timeout=60 + 120 * len(pages))
    made = folder / "made.pdf"
    if r.returncode != 0 or not made.is_file():
        lines = r.stderr.strip().splitlines() or ["tesseract gave no file"]
        raise Problem(f"Reading the words failed: {lines[-1]}")
    words = run(["pdftotext", str(made), "-"]) if shutil.which("pdftotext") else None
    return made, words is None or bool(words.stdout.strip())


def scanned(name: str, words: bool, got: int, asked: int | None) -> str:
    """The closing line: "Scanned 'Hollis contract.pdf', searchable."."""
    short = f" {got} of {asked} pages, the feeder ran out." if asked and got < asked else ""
    how = "searchable." if words else "but no words were found on it."
    return f"Scanned '{name}', {how}{short}"


def scan_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bombadil-scan", description="Scan paper into one searchable PDF.")
    p.add_argument("out", type=Path, help="the PDF to make; a name that is taken gets a number")
    p.add_argument("-d", "--device", default="", help="as `scanimage -L` names it; the only one without it")
    p.add_argument("-p", "--pages", type=int, help="how many pages; with a feeder, all of them without it")
    p.add_argument("--feeder", action="store_true", help="take the pages from the feeder, not the glass")
    p.add_argument("--duplex", action="store_true", help="scan both sides in the feeder")
    p.add_argument("--glass", action="store_true", help="take the pages from the glass, though there is a feeder")
    p.add_argument("--wait", type=int, default=WAIT, help="seconds to put the next page on the glass")
    p.add_argument("--resolution", type=int, default=300)
    p.add_argument("--gray", action="store_true")
    p.add_argument("--lang", default="eng", help="what the words are in, as tesseract names it (eng+deu for two)")
    return p


def scan_job(argv: list[str], sleep=time.sleep) -> int:
    args = scan_parser().parse_args(argv)
    need(["scanimage"], "Scanning needs sane-airscan, which is not installed yet.")
    need(["tesseract"], "Making a scan searchable needs tesseract and tesseract-data-eng, which are not installed yet.")
    if args.pages is not None and not 1 <= args.pages <= 200:
        raise Problem("Scan between 1 and 200 pages at a time.")
    have = run(["tesseract", "--list-langs"]).stdout.split()
    for lang in args.lang.split("+"):      # "eng+deu" reads both
        if lang not in have:
            raise Problem(f"Reading {lang} needs tesseract-data-{lang}, which is not installed yet.")
    out = args.out.expanduser()
    if not out.name or out.is_dir():
        raise Problem("Give the scan a file name, not a folder.")
    if out.suffix.lower() != ".pdf":
        out = out.with_name(out.name + ".pdf")
    if not out.parent.is_dir():
        raise Problem(f"There is no folder called {out.parent}.")
    try:                  # found out now, not after every page is through
        with tempfile.TemporaryFile(dir=out.parent):
            pass
    except OSError as e:
        raise Problem(f"Nothing can be saved in {out.parent}.") from e
    device = choose_scanner(args.device)
    choices = sources(device)
    # The glass is named, so that a scanner that starts on its feeder does not take pages from there. Most backends call
    # it "Flatbed" or "Platen", a few "Normal"; failing those it is the first source that is not a feeder.
    flat = [c for c in choices if not re.search(r"adf|feeder", c, re.I)]
    glass = next((c for c in flat if re.search(r"flatbed|platen|normal", c, re.I)), flat[0] if flat else "")
    tray = feeder(choices, args.duplex)
    asked = args.feeder or args.duplex
    if asked and not tray:
        raise Problem("This scanner has no feeder" + (" for both sides." if args.duplex else "."))
    if args.glass and tray and not glass:
        raise Problem("This scanner has no glass, only a feeder.")
    # Several pages go through the feeder when there is one; a scanner with only a feeder always does.
    use_tray = bool(tray) and not args.glass and (asked or not glass or (args.pages or 1) > 1)
    mode = "Gray" if args.gray else "Color"
    note("page 1")
    cache = Path(os.environ.get("XDG_CACHE_HOME") or paths.home() / ".cache") / "bombadil"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scan-", dir=cache) as folder:
        folder = Path(folder)
        pages = []
        if use_tray:
            try:
                pages = from_feeder(scan_command(device, tray, args.resolution, mode), folder, args.pages, sleep=sleep)
            except EmptyFeeder:
                if asked or not glass:
                    raise
        if not pages:
            command = scan_command(device, glass, args.resolution, mode)
            pages = from_flatbed(command, folder, args.pages or 1, args.wait, sleep=sleep)
        made, words = searchable(pages, folder, args.lang)
        done = place(made, out)
    say("100%")
    said(scanned(done.name, words, len(pages), args.pages))
    return 0


# -- the commands --

def _main(job, argv) -> int:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        return job(sys.argv[1:] if argv is None else argv)
    except Problem as e:
        say(str(e))
        return 1
    except Stopped:
        say("Stopped.")
        return 130
    except OSError as e:
        say(f"It could not go on: {e.strerror}.")
        return 1


def print_main(argv: list[str] | None = None) -> int:
    return _main(print_job, argv)


def scan_main(argv: list[str] | None = None) -> int:
    return _main(scan_job, argv)
