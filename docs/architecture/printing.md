# Printing and scanning

> **Status:** Partly shipped
> **Code:** `src/bombadil/paper.py` (`bin/bombadil-print`, `bin/bombadil-scan`), `src/bombadil/jobs.py` (`helper`, `marked`), `shell/DeskState.qml` (`_jobRow`), `src/bombadil/narrate.py`, `share/skills/bombadil-printing/`, `packaging/bombadil/root/usr/share/bombadil/migrate/005-mdns.sh`
> **Design:** [Bombadil at work, after the first four](../design/everyday-work-brief.md#after-these-in-order), item 8
> **Verified:** 2026-12-25 by running `tests/test_paper.py`, `tests/test_jobs.py`, `tests/test_desk_qml.py` and `tests/test_packaging.py`, and in an Arch container by printing through CUPS to a stand-in backend and scanning with SANE's `test` device through tesseract. No real printer or scanner was used, and nothing was tried on an installed computer ([known gaps](#known-gaps))

"Print the site plan, A3, two copies" and "scan three pages into the contracts folder" are asks like any other. The
person watches them as jobs: the desk counts the pages, the last line says what came out, and the × stops them.

## What the person sees

| Moment | On screen |
|---|---|
| The first time, setting up | an amber step for what is installed, then "Setting up Office MFP" |
| While it prints | `Printing 2 × A3` with a meter and `page 1 of 4`; the folded strip says `Printing page 1 of 4` |
| While it waits | `waiting: out of paper`, `waiting: paper jam`, `waiting: cannot reach it`, under the job's title |
| When it ends | "Printed 2 × A3 on Office MFP." |
| While it scans | `page 2 of 3`, `page 2 on the glass: 12 s`, `making it searchable` |
| When it ends | "Scanned 'Hollis contract signed.pdf', searchable." |

The × on the row stops the job, with no model: a print is also cancelled at the printer (`cancel`), and a scan leaves no
file behind. systemd signals a job's whole unit, and again as soon as the job's shell is gone, so the first signal is
the only one the command listens to: the second would cut the `cancel` short and the printer would carry on.

## How it works

```mermaid
sequenceDiagram
    participant A as the agent
    participant J as jobs (systemd unit)
    participant H as bombadil-print / bombadil-scan
    participant S as CUPS or SANE
    participant D as the desk
    A->>J: job start "Printing 2 × A3"
    J->>H: the command, output to the job's log
    H->>S: lp, or scanimage
    H->>J: ::note page 1 of 4
    J->>D: the row, every 2 s
    S-->>H: completed
    H->>J: ::said Printed 2 × A3 on Office MFP.
    J->>D: green row, and the line in the pill
```

The two commands are plain programs that any terminal can run. What makes them a job is only that the agent starts them
with the `job` tool, so they outlive the turn, are on the desk and can be stopped ([the jobs registry](desk.md#the-jobs-registry)).

**What they say.** Each line in the job's log is one of:

| Line | What it does |
|---|---|
| `::note <words>` | shown in place of the elapsed time, at most 40 characters: beside the meter when it is a short count (15 characters or fewer), else on the line under the title |
| `::said <sentence>` | the closing line of a job that went well, at most 200 characters |
| `NN%` anywhere | the meter, as for any job |
| anything else | ordinary output; the last one is what a failed job says |

agentd reads `::note` and `::said` **only from the log of a job whose command runs one of the two programs**
(`jobs.helper`). Another command that prints a line like that (a download of a page, say) only prints it: the closing
line of a job that went well never comes from a log the two programs did not write. A failed job still quotes its last
output line, as every job does. The words in `::note` and `::said` are the printer's queue name, the file name asked for,
counts and fixed sentences.

**Which printer.** The one named, else the default, else the only one that is set up. CUPS also lists printers that the
network merely advertises (`lpstat -e`), and will print to one by making a queue on the spot, so **a printer that nobody
set up is used only when its name is given**: on a hotel or office network, "print this" must not send a document to a
stranger's printer. With several and no default, or none set up, the failed job's one line names them and the agent asks.

**Printing.** `lp` hands the files to CUPS and returns. The command then asks CUPS about that one job with `ipptool`
(`job-state`, `job-impressions-completed`, the reasons the printer gives), says how far it is once a second, and ends
when CUPS does: completed, or cancelled or aborted, which is a failed job with the printer's reason. Two states never
end by themselves, so they fail the job and cancel it at CUPS: a job CUPS could not process
(`job-completed-with-errors` or `cups-filter-crashed`, which stays listed) and one held for a password
(`cups-held-for-authentication`). A PDF
that cannot be opened (locked or damaged) is refused before it is sent, because some queues would hold it for ever
without saying so. A printer that is merely out of paper, jammed or paused is waited for; a reason it gives as a
`-report` is a remark and is not shown as waiting. The page count is the document's (`pdfinfo`) times the copies,
narrowed by `--pages`; for a file whose pages cannot be known before printing there is no total and no meter: the row
says the page it is on if the printer counts, else only that it was sent.

PDFs, text and PNG, JPEG and TIFF pictures go to CUPS as they are. A file that is none of those and holds binary data
(a WEBP or HEIC photo, a Word file) is refused with a line that says to make a PDF of it: CUPS would send it to the
printer byte for byte and count it as printed.

**Scanning.** `scanimage` takes pages from the feeder (a batch, counted as the files appear) or, one at a time, from
the glass, with 20 seconds between pages to put the next one on. Which of the two: the feeder when `--feeder` or
`--duplex` asks for it, when several pages are asked for, or when the scanner has nothing else; `--glass` is the glass
in any case, and an empty feeder that nobody asked for falls back to the glass. **A feeder that stops for anything but
running out of paper (a jam, an open cover) saves nothing**: a part of a contract must not pass for the contract. A
network scanner that SANE lists twice is one scanner, a webcam (SANE's `v4l`) is not one, and a scanner on a cable is
never hidden by one on the network: with both the job asks which. `tesseract` turns the pictures into one PDF with the
words under them. The finished file is put at the name asked for, or at the next free one (`lease (2).pdf`): **a scan
never writes over a file**. A folder given as the name, or one nothing can be saved in, is refused before a page moves. The pictures of pages are kept only while the job runs.

### Installed on first need

Only CUPS is on the image (as before). The agent installs the rest in its own turn when it is first asked, as an amber
step with a restore point, with `pacman -Syu` as the system prompt asks for every install: `nss-mdns` (printers and
scanners by their `.local` names, and `avahi-daemon` turned on), `sane-airscan` (network scanners, driverless) and
`tesseract` with `tesseract-data-eng`. The commands install nothing: a missing program is the failed job's one line. On
the live stick nothing is installed, and a printer is added by its address.

`/etc/nsswitch.conf` belongs to Arch's `filesystem` package, so asking it to use mDNS is a numbered migrate step
([005](installed-os.md#the-three-ways-a-file-changes)): when `nss-mdns` is there and the `hosts:` line has no `mdns` in it,
`mdns_minimal [NOTFOUND=return]` goes in before `resolve` or `dns`. A line that already asks mDNS in any form is left as
it is. The pacman hook runs the step right after the transaction that installed `nss-mdns`.

The queue is added with `lpadmin ... -m everywhere` (no driver), which the pill reads as "Setting up Office MFP", with
the queue's underscores shown as spaces.

### Undo

A scan that a job of the turn saves while that turn still runs counts as the turn's work
([undo for your own files](home-undo.md)): `undo` moves it to the Trash with what the turn made, and `redo` brings it
back. One saved after the turn has ended is not in the pair of restore points `undo` compares, so it stays. One that a
job of an earlier turn saves while a later turn runs is left where it is and named in that undo's line, when the brain
saw who wrote it; without the brain it goes to the Trash too. Nothing brings paper back out of the printer.

## Interfaces other pieces depend on

| Interface | What it is |
|---|---|
| `bombadil-print FILE... [-d P] [-n N] [--media M] [--sides one\|long\|short] [--pages 1-3,5]` | Print, saying how far; exit 0 when CUPS completed it, 1 with a plain last line, 130 when stopped |
| `bombadil-scan OUT.pdf [-p N] [--feeder] [--duplex] [--glass] [--gray] [--lang L] [-d DEV] [--wait S] [--resolution R]` | Scan into one searchable PDF, never over a file; `--lang eng+deu` reads two languages |
| `jobs.helper(command)`, `jobs.marked(log)` | Which jobs speak of themselves, and what they said |
| `note`, `say` in a `jobs` row and record | present only when a helper said them |
| `share/skills/bombadil-printing` | The skill, linked for both CLIs; the system prompt says to print and scan with these |

## Extending it

- **A new kind of state** a printer reports: add the reason and its words to `WHY` in `paper.py`, the first that fits wins.
- **Another command that should speak like these:** add it to `_HELPER` in `jobs.py`, and only if its output is yours.
- **A scanner button or a phone photo** would be another way in to `searchable()`, which only needs pictures of pages.
- **Upload** of a scan to a shared folder is the person's press, through the browser's hands, not anything these do.

## Tests

`tests/test_paper.py` runs the two commands as programs with stand-ins for `lp`, `lpstat`, `ipptool`, `cancel`,
`pdfinfo`, `scanimage`, `tesseract` and `pdftotext` on the `PATH`: counts, reasons, cancelling on a stop sent twice,
which printer is chosen, jobs CUPS would never finish, refusals, a jam, feeder and glass, free names. `tests/test_jobs.py` holds the marker lines and who may write them, `tests/test_desk_qml.py`
the row and the strip, `tests/test_packaging.py` the migrate step. The smoke test checks that the skill is in the home
folder; it does not print or scan.

## Known gaps

- No real printer or scanner was used. A printer that reports no page count shows only that it was sent until it ends.
- A print job is forgotten by the desk after a restart of the computer, while CUPS may still print it.
- A scan is read in English unless `--lang` says otherwise.
- A locked or damaged file other than a PDF reaches CUPS; if the queue then neither finishes nor fails the job, the row
  stays until the person stops it.
- Pages from the glass are spaced by a fixed wait; there is no button to press for the next page.
- Drivers for printers that do not speak IPP Everywhere are not set up by anything here.
