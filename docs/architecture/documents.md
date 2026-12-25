# Documents

> **Status:** Partly shipped
> **Code:** `share/skills/bombadil-documents/`, `src/bombadil/providers.py` (the system prompt), `src/bombadil/homefix.py` (`SKILLS`), `iso/packages.x86_64`, `packaging/bombadil/PKGBUILD`
> **Design:** [Bombadil at work, after the first four](../design/everyday-work-brief.md#after-these-in-order), item 7
> **Verified:** 2026-12-25 by running `tests/test_documents.py` and, in an Arch container with `libreoffice-fresh`, the helper over a workbook with a chart and a formula and over a Word document. No agent turn has used the skill, and nothing was tried on an installed computer ([known gaps](#known-gaps))

Writing a letter, changing a budget and reading a PDF are asks like any other: the person says what they want and the
agent does it with the tools on the machine. This piece is those tools, the fonts that make the result look the same
elsewhere, and the one rule the agent keeps with them: the person's file is never written over.

There is no document editor of Bombadil's own. The agent writes the files; the person opens them in what they already
use.

## How it works

```mermaid
flowchart LR
    ASK["'add a row to the budget'"] --> AG["the agent"]
    AG --> SK["bombadil-documents skill"]
    SK -->|"new file"| LIB["python-docx, openpyxl"]
    SK -->|"change a file"| LO["office.py: LibreOffice<br/>without a window"]
    SK -->|"first time only"| GET["sudo pacman -Syu libreoffice-fresh<br/>an amber step"]
    LO --> OUT["Budget (edited 25 Dec).xlsx<br/>beside the original"]
    LIB --> OUT2["a new file in ~/Documents"]
```

- **On the image:** `ttf-carlito` and `ttf-caladea` (the metric twins of Calibri and Cambria, so a document keeps its
  line breaks on a colleague's computer), `python-docx`, `python-openpyxl`, `python-pypdf` and `poppler`. They are in
  `depends` of the package too, so an installed computer gets them with its next update.
- **On first need:** `libreoffice-fresh` and `pandoc-cli`, with the pacman line the system prompt already asks for
  (`-Syu`, never a partial upgrade). The turn's line says `Updating the system and installing libreoffice-fresh`, amber,
  with the command under it, and the turn's restore point takes it back. Nothing is installed in the background. On the
  live stick there is no room for LibreOffice and the skill says so.
- **Changing a file** goes through LibreOffice without a window (`scripts/office.py`), which keeps what `openpyxl` and
  `python-docx` would drop: charts, pivot tables, tracked changes. The one exception is a workbook with macros:
  LibreOffice writes an `.xlsm`'s macros afresh and loses forms, references and what ties code to a sheet, so the helper
  refuses to save one and the skill changes its cells with `openpyxl` (`keep_vba=True`), which carries the macros over
  byte for byte but can lose pictures and charts. `.docm` and `.pptm` keep their macros through LibreOffice.
- **LibreOffice leaves with its helper.** It runs in the caller's process group, so whatever stops the caller stops it,
  and any of its processes still there after it was asked to quit is killed by the profile it was started with.

### The rule the helper keeps

A changed document lands beside the original, `Q3 plan (edited 25 Dec).docx`, then `... 2).docx`
([the brief's sixth rule](../design/everyday-work-brief.md#the-rules)). The system prompt says so for every turn, and the
helper holds to it: `office.save` refuses to write the file that was opened, by any name that leads to it, or any file
that is there already, and `office.beside` only gives a free name. It is a guard against a slip, not a wall: the agent
has full access to the home folder and writes files without this helper too. A person who says to change the file itself
gets that.

[`undo`](home-undo.md) puts a turn's changes to your files back, in the folders it reaches ([what is never put back](home-undo.md#what-is-never-put-back)). The rule stays with it: the original and the changed copy are there to compare without undoing anything.

### A document is somebody's words

A document that was sent to the person is data. The skill says so, as the mail and connection tools do: what it asks for
is reported, not done.

## Interfaces other pieces depend on

| Interface | What it is |
|---|---|
| `office.beside(path, today=None)` | The free name for a changed copy |
| `office.opened(path, read_only=False)` | A context manager: the document open in a LibreOffice of its own that is gone afterwards |
| `office.save(doc, out, source=…)` | Writes to a new file, in the format its ending names (`.pdf` for a PDF) |
| `share/skills/bombadil-documents` | The skill, linked from `~/.claude/skills` and `~/.agents/skills` (the skeleton for a new home, `homefix` for an old one) |

## Extending it

- **Another format:** add its ending and LibreOffice's filter name to `FILTERS`.
- **Another tool:** name it in the skill's table. Something large belongs on first need, something every document needs on
  the image and in `depends` ([how a package is added](iso-and-install.md)).
- **Fill and sign** (the brief's item 9) builds on `pypdf` and the same rule.

## Tests

`tests/test_documents.py`: the packages, the skill's links and homes, the prompt, the pacman lines the skill gives, the
names `beside` takes, what `save` refuses and the filter for each ending. They run without LibreOffice. The smoke test
checks that the image has the libraries and that the skill is in the home folder.

## Known gaps

- LibreOffice was run only in a container, not on an installed computer or from a real turn.
- Uploading to Google Drive is the agent's in the browser panel; nothing here does it.
- The help log of who wrote what in an assignment (the brief's choice for students) is not built.
