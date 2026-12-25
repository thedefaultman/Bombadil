"""LibreOffice without a window, for changing a document and keeping everything else in it (the
bombadil-documents skill).

    import office
    out = office.beside("Budget.xlsx")            # "Budget (edited 25 Dec).xlsx", a name that is free
    with office.opened("Budget.xlsx") as doc:
        doc.Sheets.getByName("Budget").getCellRangeByName("B3").Value = 350
        office.save(doc, out, source="Budget.xlsx")

The file that was opened is never written to: `save` refuses that name, and `beside` never gives one
that is taken. Needs LibreOffice (`soffice`), which is installed on first need.
"""

import contextlib
import datetime
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# The format LibreOffice writes for each name's ending.
FILTERS = {
    ".xlsx": "Calc MS Excel 2007 XML", ".xls": "MS Excel 97", ".ods": "calc8", ".csv": "Text - txt - csv (StarCalc)",
    ".docx": "MS Word 2007 XML", ".doc": "MS Word 97", ".odt": "writer8", ".rtf": "Rich Text Format",
    ".pptx": "Impress MS PowerPoint 2007 XML", ".ppt": "MS PowerPoint 97", ".odp": "impress8",
    # With their macros, which the endings above would drop.
    ".docm": "MS Word 2007 XML VBA", ".pptm": "Impress MS PowerPoint 2007 XML VBA",
}
# LibreOffice writes a workbook's macros afresh, and forms, references and what ties code to a sheet are lost.
NOT_WRITTEN = {".xlsm": "LibreOffice would break this workbook's macros: change its cells with openpyxl, "
                        "keep_vba=True, and save it beside (see the skill)"}
PDF = {"Calc": "calc_pdf_Export", "Text": "writer_pdf_Export", "Presentation": "impress_pdf_Export"}


def beside(path, today: datetime.date | None = None) -> Path:
    """A free name next to `path` for the changed copy: "Q3 plan (edited 30 Sep).docx", then "... 2)"."""
    path = Path(path)
    day = today or datetime.date.today()     # noqa: DTZ011  (the person's own day)
    mark = f"edited {day.day} {MONTHS[day.month - 1]}"
    n = 1
    while True:
        name = f"{path.stem} ({mark}{'' if n == 1 else f' {n}'}){path.suffix}"
        candidate = path.with_name(name)
        if not os.path.lexists(candidate):
            return candidate
        n += 1


def _prop(name, value):
    from com.sun.star.beans import PropertyValue

    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def _given(path) -> Path:
    """The name LibreOffice is handed: the folder followed to where it is, the file under the name it was asked by
    (LibreOffice tells what a file is from its ending, which a link's target may not have)."""
    path = Path(path)
    return path.parent.resolve() / path.name


def _left(mark: str):
    """The processes still running that were started with `mark`: `soffice` is a launcher, and the program itself
    is its child, which outlives it when it is killed."""
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        with contextlib.suppress(OSError):
            if mark.encode() in (entry / "cmdline").read_bytes():
                yield int(entry.name)


def _url(path) -> str:
    import uno

    return uno.systemPathToFileUrl(os.path.abspath(path))


@contextlib.contextmanager
def opened(path, *, read_only: bool = False):
    """The document at `path`, open in a LibreOffice of its own that goes away afterwards."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    if shutil.which("soffice") is None:
        raise RuntimeError("LibreOffice is not installed (see the skill: install it first)")
    import uno

    with tempfile.TemporaryDirectory(prefix="bombadil-office-", ignore_cleanup_errors=True) as profile:
        pipe = f"bombadil-office-{os.getpid()}-{time.monotonic_ns()}"
        mine = f"-env:UserInstallation={Path(profile).as_uri()}"
        # In the caller's process group, so that whatever stops the caller's whole group stops LibreOffice too.
        office = subprocess.Popen(
            ["soffice", "--headless", "--norestore", "--nologo", f"--accept=pipe,name={pipe};urp;", mine],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        desktop = None
        try:
            local = uno.getComponentContext()
            resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
            for _ in range(150):
                try:
                    ctx = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
                    break
                except Exception:      # noqa: BLE001 - not listening yet
                    if office.poll() is not None:
                        raise RuntimeError("LibreOffice stopped while it was starting") from None
                    time.sleep(0.2)
            else:
                raise RuntimeError("LibreOffice did not start in 30 seconds")
            desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
            flags = [_prop("Hidden", True)] + ([_prop("ReadOnly", True)] if read_only else [])
            doc = desktop.loadComponentFromURL(_url(_given(path)), "_blank", 0, tuple(flags))
            if doc is None:
                raise RuntimeError(f"LibreOffice could not open {Path(path).name}")
            try:
                yield doc
            finally:
                doc.close(True)
        finally:
            with contextlib.suppress(Exception):
                if desktop is not None:
                    desktop.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                office.wait(timeout=20)
            for pid in _left(mine):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
            office.wait()


def _filter(doc, out: Path) -> str:
    suffix = out.suffix.lower()
    if suffix == ".pdf":
        for kind, name in PDF.items():
            if doc.supportsService({"Calc": "com.sun.star.sheet.SpreadsheetDocument",
                                    "Text": "com.sun.star.text.TextDocument",
                                    "Presentation": "com.sun.star.presentation.PresentationDocument"}[kind]):
                return name
        raise ValueError("this kind of document cannot be saved as PDF")
    if suffix in NOT_WRITTEN:
        raise ValueError(NOT_WRITTEN[suffix])
    if suffix not in FILTERS:
        raise ValueError(f"cannot save as {suffix or 'a file with no ending'}")
    return FILTERS[suffix]


def save(doc, out, *, source) -> Path:
    """Write the document to `out`, a new file. Refuses to write over `source`, the file it was opened from,
    or over any file that is there already."""
    out = Path(out)
    # The name is followed once, and what is checked is what is written: read as text, "link/../name" is another file.
    target = out.resolve()
    if target == Path(source).resolve():
        raise ValueError("never write over the person's file: save it beside, with office.beside()")
    if os.path.lexists(out) or os.path.lexists(target):
        raise FileExistsError(f"{out} is there already: take a free name from office.beside()")
    doc.storeToURL(_url(target), (_prop("FilterName", _filter(doc, target)),))
    return target
