"""bombadil-print and bombadil-scan, with stand-ins on PATH for lp, lpstat, ipptool, cancel, pdfinfo, scanimage and
tesseract, and the parts of the job table and the narrator that read what they say."""

import os
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from bombadil import jobs, narrate, paper

ROOT = Path(__file__).resolve().parents[1]
PRINT, SCAN = ROOT / "bin" / "bombadil-print", ROOT / "bin" / "bombadil-scan"
SKILL = ROOT / "share" / "skills" / "bombadil-printing" / "SKILL.md"


def stand_in(folder: Path, name: str, body: str):
    path = folder / name
    path.write_text(f"#!{sys.executable}\nimport os, sys\nHERE = os.path.dirname(os.path.abspath(__file__))\n"
                    f"with open(os.path.join(HERE, 'calls'), 'a') as f:\n"
                    f"    f.write(os.path.basename(sys.argv[0]) + ' ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                    + textwrap.dedent(body), encoding="utf-8")
    path.chmod(0o755)


class Desk:
    """A folder of stand-in programs, the only ones the helpers can find, and how to run a helper with them."""

    def __init__(self, tmp_path: Path):
        self.bin = tmp_path / "bin"
        self.work = tmp_path / "work"
        self.bin.mkdir()
        self.work.mkdir()
        self.env = {**os.environ, "PATH": str(self.bin), "HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path / "cache")}

    def run(self, program: Path, *args, **kw):
        return subprocess.run([sys.executable, str(program), *args], cwd=self.work, env=self.env, capture_output=True,
                              text=True, timeout=60, **kw)

    def calls(self) -> list[str]:
        log = self.bin / "calls"
        return log.read_text().splitlines() if log.exists() else []

    def cups(self, printers=("Office_MFP",), default="Office_MFP", states=("completed",), impressions=(), reasons="none",
             pages=2, refuse="", advertised=(), temporary=(), job_reasons="none", slow_cancel=0):
        """A print service that answers with `states` in turn, the last one for good. `printers` are set up;
        `advertised` ones are only seen on the network, and `temporary` ones are queues CUPS made by itself."""
        stand_in(self.bin, "lpstat", f"""
            if sys.argv[1] == "-e":
                print({chr(10).join((*printers, *advertised))!r})
            elif sys.argv[1] == "-v":
                for name in {list(printers)!r}:
                    print("device for %s: ipp://%s.local/ipp/print" % (name, name))
            elif sys.argv[1] == "-d":
                print("system default destination: {default}" if {default!r} else "no system default destination")
            """)
        stand_in(self.bin, "lp", f"""
            if {refuse!r}:
                sys.stderr.write("lp: " + {refuse!r} + "\\n"); sys.exit(1)
            print("request id is " + sys.argv[sys.argv.index("-d") + 1] + "-7 (1 file(s))")
            """)
        stand_in(self.bin, "cancel", f"""
            import time
            time.sleep({slow_cancel})
            open(os.path.join(HERE, "cancelled"), "w").write(sys.argv[1])
            """)
        stand_in(self.bin, "pdfinfo", f"print('Pages:          {pages}')")
        stand_in(self.bin, "ipptool", f"""
            if "printers/" in sys.argv[-2]:
                name = sys.argv[-2].rsplit("/", 1)[1]
                print("        printer-is-temporary (boolean) = " + ("true" if name in {list(temporary)!r} else "false"))
                print("        printer-state-reasons (keyword) = {reasons}")
            else:
                count = os.path.join(HERE, "asked")
                n = int(open(count).read()) if os.path.exists(count) else 0
                open(count, "w").write(str(n + 1))
                states, done = {list(states)!r}, {list(impressions)!r}
                print("        job-state (enum) = " + states[min(n, len(states) - 1)])
                print("        job-state-reasons (keyword) = {job_reasons}")
                if done:
                    print("        job-impressions-completed (integer) = %d" % done[min(n, len(done) - 1)])
            """)

    def scanner(self, sources="Flatbed|ADF", feed=2, fail="", devices=("airscan:e0:Office MFP",), words="Hollis",
                jam=0):
        """A scanner and a tesseract that read `words` off every page."""
        stand_in(self.bin, "scanimage", f"""
            a = sys.argv[1:]
            if a[:1] == ["-f"]:
                print({chr(10).join(devices)!r}); sys.exit()
            if "-A" in a:
                print("    --source {sources} [Flatbed]"); sys.exit()
            if {fail!r}:
                sys.stderr.write("scanimage: " + {fail!r} + "\\n"); sys.exit(1)
            batch = next((x.split("=", 1)[1] for x in a if x.startswith("--batch=")), "")
            if not batch:
                sys.stdout.buffer.write(b"PNG page"); sys.exit()
            if {jam}:
                for i in range(1, {jam} + 1):
                    open(batch % i, "wb").write(b"PNG page")
                sys.stderr.write("scanimage: sane_start: Document feeder jammed\\n"); sys.exit(6)
            count = next((int(x.split("=", 1)[1]) for x in a if x.startswith("--batch-count=")), 99)
            for i in range(1, min(count, {feed}) + 1):
                open(batch % i, "wb").write(b"PNG page")
            if {feed} < count:
                sys.stderr.write("scanimage: sane_start: Document feeder out of documents\\n"); sys.exit(7 if not {feed} else 0)
            """)
        stand_in(self.bin, "tesseract", """
            if "--list-langs" in sys.argv:
                print("List of available languages (2):\\neng\\nosd"); sys.exit()
            pages = [p for p in open(sys.argv[1]).read().split("\\n") if p]
            open(sys.argv[2] + ".pdf", "wb").write(b"%PDF " + str(len(pages)).encode())
            """)
        stand_in(self.bin, "pdftotext", f"print({words!r})")


@pytest.fixture
def desk(tmp_path):
    d = Desk(tmp_path)
    (d.work / "plan.pdf").write_bytes(b"%PDF")
    return d


def closing(r) -> str:
    """What the job table would take for the closing line."""
    return jobs.marked(r.stdout)[1]


# -- printing --

def test_printing_counts_the_pages_and_says_where_they_went(desk):
    desk.cups(states=("processing", "processing", "completed"), impressions=(1, 3, 4))
    r = desk.run(PRINT, "-n", "2", "--media", "A3", "plan.pdf")
    assert r.returncode == 0, r.stdout
    assert "::note page 1 of 4" in r.stdout and "::note page 3 of 4" in r.stdout and "25%" in r.stdout
    assert closing(r) == "Printed 2 × A3 on Office MFP."
    lp = next(c for c in desk.calls() if c.startswith("lp "))
    assert lp == "lp -d Office_MFP -n 2 -o media=A3 -- plan.pdf"


def test_pages_and_both_sides_reach_the_printer(desk):
    desk.cups(pages=10)
    r = desk.run(PRINT, "--pages", "2-4,7", "--sides", "long", "plan.pdf")
    assert r.returncode == 0, r.stdout
    assert closing(r) == "Printed 4 pages on Office MFP."
    lp = next(c for c in desk.calls() if c.startswith("lp "))
    assert lp == "lp -d Office_MFP -n 1 -o sides=two-sided-long-edge -o page-ranges=2-4,7 -- plan.pdf"


@pytest.mark.parametrize("printers,default,named,expect", [
    ((), "", "", "No printer is set up. Ask me to set one up."),
    ((), "", "kitchen", "There is no printer called kitchen. Set up: none."),
    (("A", "B"), "", "", "Say which printer: A, B."),
    (("Office_MFP",), "Office_MFP", "kitchen", "There is no printer called kitchen. Set up: Office MFP."),
])
def test_a_printer_that_cannot_be_chosen_is_a_plain_line(desk, printers, default, named, expect):
    desk.cups(printers=printers, default=default)
    r = desk.run(PRINT, *(["-d", named] if named else []), "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1] == expect
    assert not any(c.startswith("lp ") for c in desk.calls())


def test_the_only_printer_and_a_name_with_spaces_are_found(desk):
    desk.cups(printers=("Office_MFP",), default="")
    assert desk.run(PRINT, "plan.pdf").returncode == 0
    desk.cups(printers=("Other", "Office_MFP"), default="Other")
    r = desk.run(PRINT, "-d", "office mfp", "plan.pdf")
    assert r.returncode == 0 and closing(r).endswith("on Office MFP.")


def test_a_refusal_a_missing_file_and_a_stopped_job_fail_with_their_own_line(desk):
    desk.cups(refuse="Unsupported document-format")
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip().endswith("Office MFP did not take it: Unsupported document-format")
    desk.cups()
    r = desk.run(PRINT, "nothing.pdf")
    assert r.returncode == 1 and r.stdout.strip() == "There is no file called nothing.pdf."
    desk.cups(states=("canceled",))
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip().endswith("Office MFP stopped the job: it was cancelled.")
    r = desk.run(PRINT, "--pages", "5-9", "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip().endswith("The pages 5-9 are not in this document.")


def test_a_printer_out_of_paper_is_said_while_it_waits(desk):
    desk.cups(states=("processing", "processing", "completed"), reasons="media-empty-error")
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 0 and "::note waiting: out of paper" in r.stdout


def test_a_job_stopped_from_the_desk_is_cancelled_at_the_printer(desk):
    desk.cups(states=("processing",))
    process = subprocess.Popen([sys.executable, str(PRINT), "plan.pdf"], cwd=desk.work, env=desk.env,
                               stdout=subprocess.PIPE, text=True)
    deadline = time.time() + 20
    while "::note" not in process.stdout.readline():
        assert time.time() < deadline
    process.send_signal(signal.SIGTERM)
    out, _ = process.communicate(timeout=20)
    assert process.returncode == 130 and out.strip().splitlines()[-1] == "Stopped."
    assert "cancel Office_MFP-7" in desk.calls()


def test_stopping_twice_does_not_cut_the_cancel_short(desk):
    """systemd signals a job's whole unit, and again the moment its shell is gone."""
    desk.cups(states=("processing",), slow_cancel=1)
    process = subprocess.Popen([sys.executable, str(PRINT), "plan.pdf"], cwd=desk.work, env=desk.env,
                               stdout=subprocess.PIPE, text=True, start_new_session=True)
    deadline = time.time() + 20
    while "::note" not in process.stdout.readline():
        assert time.time() < deadline
    os.killpg(process.pid, signal.SIGTERM)
    while not any(c.startswith("cancel ") for c in desk.calls()):
        assert time.time() < deadline
        time.sleep(0.02)
    os.killpg(process.pid, signal.SIGTERM)
    out, _ = process.communicate(timeout=20)
    assert process.returncode == 130 and out.strip().splitlines()[-1] == "Stopped."
    assert (desk.bin / "cancelled").read_text() == "Office_MFP-7"


def test_a_printer_the_network_only_advertises_is_used_only_when_named(desk):
    desk.cups(printers=(), default="", advertised=("Cafe_Printer",))
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip() == \
        "No printer is set up. On the network: Cafe Printer. Name one, or ask me to set it up."
    assert not any(c.startswith("lp ") for c in desk.calls())
    assert desk.run(PRINT, "-d", "cafe printer", "plan.pdf").returncode == 0
    assert any(c.startswith("lp -d Cafe_Printer ") for c in desk.calls())


def test_a_queue_cups_made_by_itself_is_not_one_that_was_set_up(desk):
    desk.cups(printers=("Cafe_Printer",), default="", temporary=("Cafe_Printer",))
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip().startswith("No printer is set up.")
    assert not any(c.startswith("lp ") for c in desk.calls())


@pytest.mark.parametrize("job_reasons,expect", [
    ("job-completed-with-errors", "Office MFP could not print it: the file could not be printed."),
    ("cups-held-for-authentication", "Office MFP could not print it: the printer asks for a password."),
    ("cups-filter-crashed", "Office MFP could not print it: the file could not be printed."),
])
def test_a_job_cups_will_never_finish_fails_and_is_cancelled(desk, job_reasons, expect):
    desk.cups(states=("processing-stopped",), job_reasons=job_reasons)
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1] == expect
    assert "cancel Office_MFP-7" in desk.calls()


def test_a_printer_that_is_only_stopped_is_waited_for(desk):
    desk.cups(states=("processing-stopped", "completed"), job_reasons="printer-stopped", reasons="paused")
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 0 and "::note waiting: the printer is paused" in r.stdout


@pytest.mark.parametrize("error,expect", [
    ("Command Line Error: Incorrect password", "plan.pdf is locked with a password, so it cannot be printed."),
    ("Syntax Error: Couldn't read xref table", "plan.pdf is damaged and cannot be read, so it cannot be printed."),
])
def test_a_pdf_that_cannot_be_read_is_not_sent(desk, error, expect):
    desk.cups()
    stand_in(desk.bin, "pdfinfo", f"sys.stderr.write({error!r} + '\\n'); sys.exit(1)")
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip() == expect
    assert not any(c.startswith("lp ") for c in desk.calls())


@pytest.mark.parametrize("name,data", [
    ("photo.webp", b"RIFF\x24\x1a\x00\x00WEBPVP8 \x18\x00"),
    ("photo.heic", b"\x00\x00\x00\x18ftypheic"),
    ("lease.docx", b"PK\x03\x04\x14\x00\x06\x00"),
])
def test_a_file_cups_would_send_as_it_is_never_reaches_it(desk, name, data):
    desk.cups()
    (desk.work / name).write_bytes(data)
    r = desk.run(PRINT, name)
    assert r.returncode == 1 and r.stdout.strip() == f"{name} cannot be printed as it is: make a PDF of it first."
    assert not any(c.startswith("lp ") for c in desk.calls())


@pytest.mark.parametrize("name,data", [
    ("notes.txt", "Zürich, 3 pm\n".encode()),
    ("plan.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0d"),
    ("photo.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"),
    ("page.tif", b"II*\x00\x08\x00\x00\x00"),
])
def test_what_cups_can_draw_is_sent(desk, name, data):
    desk.cups()
    (desk.work / name).write_bytes(data)
    r = desk.run(PRINT, name)
    assert r.returncode == 0, r.stdout


def test_a_remark_of_the_printer_is_not_shown_as_waiting(desk):
    desk.cups(states=("processing", "processing", "completed"), impressions=(1, 2), reasons="media-empty-report")
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 0 and "waiting" not in r.stdout and "::note page 1 of 2" in r.stdout


def test_printing_without_cups_says_so(desk):
    r = desk.run(PRINT, "plan.pdf")
    assert r.returncode == 1 and r.stdout.strip() == "Printing needs cups, which is not on this computer."


@pytest.mark.parametrize("copies,total,media,expect", [
    (1, 1, "", "Printed 1 page on Office MFP."),
    (1, 3, "A4", "Printed 3 A4 pages on Office MFP."),
    (1, None, "", "Printed it on Office MFP."),
    (3, 9, "", "Printed 3 copies on Office MFP."),
])
def test_the_closing_line_of_a_print(copies, total, media, expect):
    assert paper.printed(copies, total, media, "Office_MFP") == expect


def test_a_print_cups_no_longer_answers_for_is_only_said_to_be_sent():
    assert paper.printed(2, 4, "A3", "Office_MFP", sure=False) == "Sent 2 × A3 to Office MFP."


def test_the_pages_a_range_picks():
    assert [paper.picked("1-3,5", 10), paper.picked("2", 1), paper.picked("8-12", 10), paper.picked("1,1-2", 9)] \
        == [4, 0, 3, 2]


# -- scanning --

def test_pages_from_the_feeder_become_one_searchable_pdf(desk):
    desk.scanner(feed=3)
    r = desk.run(SCAN, "--pages", "3", "Hollis contract signed.pdf")
    assert r.returncode == 0, r.stdout
    assert closing(r) == "Scanned 'Hollis contract signed.pdf', searchable."
    assert (desk.work / "Hollis contract signed.pdf").read_bytes() == b"%PDF 3"
    scan = next(c for c in desk.calls() if "--batch=" in c)
    assert "--source ADF" in scan and "--batch-count=3" in scan and "--mode Color" in scan
    assert "::note page 3 of 3" in r.stdout and "::note making it searchable" in r.stdout
    assert not list((desk.work.parent / "cache" / "bombadil").iterdir())   # no pictures of pages are left behind


def test_a_feeder_that_runs_out_early_keeps_the_pages_it_gave(desk):
    desk.scanner(feed=2)
    r = desk.run(SCAN, "--pages", "3", "lease")
    assert r.returncode == 0, r.stdout
    assert closing(r) == "Scanned 'lease.pdf', searchable. 2 of 3 pages, the feeder ran out."


def test_an_empty_feeder_and_a_scanner_that_fails_say_so(desk):
    desk.scanner(feed=0)
    r = desk.run(SCAN, "--feeder", "lease.pdf")
    assert r.returncode == 1 and r.stdout.strip().endswith("The feeder is empty.")
    desk.scanner(fail="sane_start: Error during device I/O")
    r = desk.run(SCAN, "lease.pdf")
    assert r.returncode == 1 and r.stdout.strip().endswith("The scanner stopped: sane_start: Error during device I/O")
    assert not (desk.work / "lease.pdf").exists()


def test_a_jam_partway_is_a_failure_and_saves_nothing(desk):
    desk.scanner(jam=2)
    r = desk.run(SCAN, "--feeder", "contract.pdf")
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1] == \
        "The scanner stopped after page 2: sane_start: Document feeder jammed. Nothing was saved."
    assert not (desk.work / "contract.pdf").exists()


def test_a_scanner_with_only_a_feeder_takes_every_page(desk):
    desk.scanner(sources="ADF|ADF Duplex", feed=5)
    r = desk.run(SCAN, "lease.pdf")
    assert r.returncode == 0, r.stdout
    assert (desk.work / "lease.pdf").read_bytes() == b"%PDF 5"


def test_several_pages_come_off_the_glass_when_asked_or_when_the_feeder_is_empty(desk):
    desk.scanner(feed=3)
    r = desk.run(SCAN, "--glass", "--pages", "2", "--wait", "1", "card.pdf")
    assert r.returncode == 0, r.stdout
    assert not any("--batch=" in c for c in desk.calls()) and (desk.work / "card.pdf").read_bytes() == b"%PDF 2"
    desk.scanner(feed=0)
    r = desk.run(SCAN, "--pages", "2", "--wait", "1", "book.pdf")
    assert r.returncode == 0, r.stdout
    assert (desk.work / "book.pdf").read_bytes() == b"%PDF 2"


def test_a_network_scanner_does_not_hide_one_on_a_cable(desk):
    desk.scanner(devices=("genesys:libusb:001:004", "escl:http://10.0.0.9", "airscan:e0:Office MFP"))
    r = desk.run(SCAN, "x.pdf")
    assert r.returncode == 1 and r.stdout.strip() == \
        "Say which scanner with -d: genesys:libusb:001:004, airscan:e0:Office MFP."


def test_a_webcam_is_not_a_scanner(desk):
    desk.scanner(devices=("v4l:/dev/video0", "airscan:e0:Office MFP"))
    r = desk.run(SCAN, "x.pdf")
    assert r.returncode == 0, r.stdout
    assert any("-d airscan:e0:Office MFP" in c for c in desk.calls())
    desk.scanner(devices=("v4l:/dev/video0",))
    r = desk.run(SCAN, "y.pdf")
    assert r.stdout.strip() == "No scanner was found. Is it on, and on this network?"


def test_glass_that_a_backend_calls_normal_is_the_glass(desk):
    desk.scanner(sources="Normal|ADF Front", feed=0)
    r = desk.run(SCAN, "page.pdf")
    assert r.returncode == 0, r.stdout
    assert any("--source Normal" in c for c in desk.calls()) and not any("--batch=" in c for c in desk.calls())


def test_a_scanner_with_only_a_feeder_has_no_glass_to_take_from(desk):
    desk.scanner(sources="ADF|ADF Duplex")
    r = desk.run(SCAN, "--glass", "x.pdf")
    assert r.returncode == 1 and r.stdout.strip() == "This scanner has no glass, only a feeder."


def test_a_file_that_cannot_be_filled_is_taken_away(tmp_path, monkeypatch):
    (tmp_path / "made.pdf").write_bytes(b"%PDF whole")

    def full(source, to):
        to.write(source.read(4))
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(paper.shutil, "copyfileobj", full)
    with pytest.raises(OSError, match="No space"):
        paper.place(tmp_path / "made.pdf", tmp_path / "lease.pdf")
    assert not (tmp_path / "lease.pdf").exists()


def test_two_languages_are_read_together(desk):
    desk.scanner()
    assert desk.run(SCAN, "--lang", "eng+osd", "x.pdf").returncode == 0
    r = desk.run(SCAN, "--lang", "eng+deu", "y.pdf")
    assert r.stdout.strip() == "Reading deu needs tesseract-data-deu, which is not installed yet."


@pytest.mark.parametrize("out,expect", [
    ("contracts", "Give the scan a file name, not a folder."),
    (".", "Give the scan a file name, not a folder."),
    ("/proc/self/lease.pdf", "Nothing can be saved in /proc/self."),
])
def test_a_scan_with_nowhere_to_go_is_refused_before_a_page_moves(desk, out, expect):
    desk.scanner()
    (desk.work / "contracts").mkdir()
    r = desk.run(SCAN, out)
    assert r.returncode == 1 and r.stdout.strip() == expect
    assert not any(c.startswith("scanimage ") for c in desk.calls())


def test_a_scan_never_writes_over_a_file(desk):
    desk.scanner()
    (desk.work / "lease.pdf").write_bytes(b"signed")
    r = desk.run(SCAN, "lease.pdf")
    assert r.returncode == 0 and closing(r).startswith("Scanned 'lease (2).pdf'")
    assert (desk.work / "lease.pdf").read_bytes() == b"signed"
    r = desk.run(SCAN, "lease.pdf")
    assert closing(r).startswith("Scanned 'lease (3).pdf'")


def test_one_page_is_scanned_from_the_glass_and_more_wait_for_the_next_one(desk):
    desk.scanner(sources="Flatbed")
    r = desk.run(SCAN, "one.pdf")
    assert r.returncode == 0 and "--source Flatbed" in "\n".join(desk.calls())
    r = desk.run(SCAN, "--pages", "2", "--wait", "2", "two.pdf")
    assert r.returncode == 0, r.stdout
    assert "::note page 2 on the glass: 2 s" in r.stdout and "::note page 2 of 2" in r.stdout
    assert (desk.work / "two.pdf").read_bytes() == b"%PDF 2"


def test_a_scan_with_no_words_says_so(desk):
    desk.scanner(words="")
    r = desk.run(SCAN, "photo.pdf")
    assert closing(r) == "Scanned 'photo.pdf', but no words were found on it."


@pytest.mark.parametrize("args,devices,expect", [
    ((), (), "No scanner was found. Is it on, and on this network?"),
    ((), ("escl:a", "escl:b"), "Say which scanner with -d: escl:a, escl:b."),
    (("--lang", "deu"), ("escl:a",), "Reading deu needs tesseract-data-deu, which is not installed yet."),
])
def test_what_stops_a_scan_before_it_starts(desk, args, devices, expect):
    desk.scanner(devices=devices)
    r = desk.run(SCAN, *args, "x.pdf")
    assert r.returncode == 1 and r.stdout.strip() == expect


def test_without_the_tools_a_scan_says_what_to_install(desk):
    r = desk.run(SCAN, "x.pdf")
    assert r.stdout.strip() == "Scanning needs sane-airscan, which is not installed yet."
    desk.scanner()
    (desk.bin / "tesseract").unlink()
    r = desk.run(SCAN, "x.pdf")
    assert "needs tesseract and tesseract-data-eng" in r.stdout


def test_the_feeder_of_a_scanner_is_found_by_its_name():
    assert paper.feeder(["Flatbed", "Automatic Document Feeder"], False) == "Automatic Document Feeder"
    assert paper.feeder(["Flatbed", "ADF Duplex", "ADF"], False) == "ADF"
    assert paper.feeder(["Flatbed", "ADF", "ADF Duplex"], True) == "ADF Duplex"
    assert paper.feeder(["Flatbed", "ADF"], True) == "" and paper.feeder(["Flatbed"], False) == ""


# -- the job table and the pill --

@pytest.mark.parametrize("command,expect", [
    ("bombadil-print -n 2 plan.pdf", True), ("/usr/bin/bombadil-scan x.pdf", True),
    ("cd ~/Documents && bombadil-scan x.pdf", True), ("echo bombadil-print", False),
    ("curl https://example.com/bombadil-print", False), ("bombadil-printer x", False),
])
def test_only_the_two_commands_speak_in_the_log(command, expect):
    assert jobs.helper(command) is expect


def test_what_a_helper_says_is_taken_out_of_its_log():
    log = "::note sent to X\n::note page 1 of 2\npage 1 of 2, 50%\n::said Printed 2 pages on X.\n"
    assert jobs.marked(log) == ("page 1 of 2", "Printed 2 pages on X.", "page 1 of 2, 50%\n")
    assert jobs.reading(jobs.marked(log)[2]) == (50.0, "page 1 of 2, 50%")


def test_the_narrator_names_the_printer_and_calls_a_helper_job_by_its_title():
    assert narrate.shell_step("sudo lpadmin -p Office_MFP -E -v ipp://p.local/ipp/print -m everywhere").text \
        == "Setting up Office MFP"
    assert narrate.shell_step("bombadil-print -n 2 plan.pdf").text == "Printing plan.pdf"
    assert narrate.shell_step("scanimage -L").text == "Looking for scanners"
    step = narrate.tool_step("mcp__bombadil-os__job",
                             {"op": "start", "title": "Printing 2 × A3", "command": "bombadil-print -n 2 p.pdf"})
    assert step.text == "Printing 2 × A3"


# -- the skill and the image --

def test_the_skill_reaches_both_clis_and_every_home():
    for skills in (".claude/skills", ".agents/skills"):
        link = ROOT / "packaging/bombadil/root/etc/skel" / skills / "bombadil-printing"
        assert os.readlink(link) == "/usr/share/bombadil/share/skills/bombadil-printing"
    from bombadil import homefix
    assert "bombadil-printing" in homefix.SKILLS


def test_the_skill_installs_on_first_need_with_a_full_upgrade_and_the_image_does_not_carry_it():
    text = SKILL.read_text(encoding="utf-8")
    image = (ROOT / "iso" / "packages.x86_64").read_text().split()
    for package in ("nss-mdns", "sane-airscan", "tesseract", "tesseract-data-eng"):
        assert package not in image and package in text
    assert "cups" in image
    for line in text.splitlines():
        if "pacman -S" in line and "-Q" not in line.split("pacman -S")[0][-6:]:
            assert "pacman -Syu --needed --noconfirm" in line
    assert "/run/archiso" in text
    assert "|| sudo" not in text      # the pill would say it installed what was already there


def test_the_agent_is_told_to_print_and_scan_as_jobs():
    from bombadil import providers
    assert "bombadil-print and scan with bombadil-scan, each as a job (the bombadil-printing skill)" \
        in providers.system_prompt()


def test_both_commands_are_programs():
    assert os.access(PRINT, os.X_OK) and os.access(SCAN, os.X_OK)
