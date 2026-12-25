"""Documents: what rides on the image, the bombadil-documents skill and its LibreOffice helper
(docs/architecture/documents.md)."""

import datetime
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bombadil import homefix, providers

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "share/skills/bombadil-documents"
PACKAGES = ("ttf-carlito", "ttf-caladea", "python-docx", "python-openpyxl", "python-pypdf", "poppler")
FIRST_NEED = ("libreoffice-fresh", "libreoffice-still", "pandoc-cli")


def office():
    spec = importlib.util.spec_from_file_location("office", SKILL / "scripts/office.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def packaged() -> set:
    return {line.split()[0] for line in (ROOT / "iso/packages.x86_64").read_text().splitlines()
            if line.strip() and not line.startswith("#")}


def test_the_image_has_the_fonts_and_libraries_and_not_the_large_tools():
    names = packaged()
    assert names.issuperset(PACKAGES)
    assert not names.intersection(FIRST_NEED)
    pkgbuild = (ROOT / "packaging/bombadil/PKGBUILD").read_text()
    depends = pkgbuild[pkgbuild.index("depends=("):pkgbuild.index(")", pkgbuild.index("depends=("))]
    for package in PACKAGES:
        assert package in depends.split()      # an installed computer gets them with the next update


def test_the_skill_reaches_both_clis_and_every_home():
    skill = (SKILL / "SKILL.md").read_text()
    assert skill.startswith("---\nname: bombadil-documents\ndescription: ")
    skel = ROOT / "packaging/bombadil/root/etc/skel"
    for where in (".claude/skills", ".agents/skills"):
        link = skel / where / "bombadil-documents"
        assert link.is_symlink() and os.readlink(link) == "/usr/share/bombadil/share/skills/bombadil-documents"
    assert "bombadil-documents" in homefix.SKILLS
    smoke = (ROOT / "packaging/bombadil/root/usr/bin/bombadil-smoke").read_text()
    assert ("check documents-skill-installed as_user test -f /home/user/.claude/skills/bombadil-documents/SKILL.md "
            "-a -f /home/user/.agents/skills/bombadil-documents/SKILL.md") in smoke
    assert "check documents-libraries python3 -c 'import docx, openpyxl, pypdf'" in smoke


def test_the_agent_is_told_never_to_write_over_a_document():
    prompt = providers.base_prompt()
    assert "Never write over a document the person has" in prompt and "bombadil-documents" in prompt
    skill = (SKILL / "SKILL.md").read_text()
    assert "Never write over their file" in skill and "office.beside(path)" in skill


def test_the_skill_installs_the_large_tools_with_a_full_upgrade_and_only_on_first_need():
    skill = (SKILL / "SKILL.md").read_text()
    assert "sudo pacman -Syu --needed --noconfirm libreoffice-fresh" in skill
    assert "sudo pacman -Syu --needed --noconfirm pandoc-cli" in skill
    assert "pacman -S " not in skill and "pacman -Sy " not in skill     # never a partial upgrade


def test_the_changed_copy_takes_a_free_name_beside_the_original(tmp_path):
    original = tmp_path / "Q3 plan.docx"
    original.write_bytes(b"theirs")
    day = datetime.date(2026, 9, 30)
    first = office().beside(original, day)
    assert first == tmp_path / "Q3 plan (edited 30 Sep).docx"
    first.write_bytes(b"x")
    second = office().beside(original, day)
    assert second.name == "Q3 plan (edited 30 Sep 2).docx"
    second.symlink_to(tmp_path / "gone")      # a name that is taken by a broken link is taken
    assert office().beside(original, day).name == "Q3 plan (edited 30 Sep 3).docx"
    assert original.read_bytes() == b"theirs"


def test_a_file_with_no_ending_or_in_the_working_folder_works_too(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert office().beside("notes", datetime.date(2026, 1, 5)) == Path("notes (edited 5 Jan)")


class Document:
    def __init__(self, *services):
        self.services, self.stored = services, []

    def supportsService(self, name):      # LibreOffice's name
        return name in self.services

    def storeToURL(self, url, props):
        self.stored.append(url)


def test_saving_never_writes_over_the_file_that_was_opened_or_one_that_is_there(tmp_path):
    original = tmp_path / "Budget.xlsx"
    original.write_bytes(b"theirs")
    link = tmp_path / "same.xlsx"
    link.symlink_to(original)
    other = tmp_path / "Other.xlsx"
    other.write_bytes(b"x")
    helper, doc = office(), Document()
    helper._url = lambda path: Path(os.path.abspath(path)).as_uri()      # what LibreOffice makes of a name
    helper._prop = lambda name, value: (name, value)
    for out in (original, link, tmp_path / "." / "Budget.xlsx"):
        with pytest.raises(ValueError, match="never write over"):
            helper.save(doc, out, source=original)
    with pytest.raises(FileExistsError):
        helper.save(doc, other, source=original)
    # Read as text, this name is "Budget.xlsx" beside the link; followed, it is the file beside the folder it links to.
    elsewhere = tmp_path / "elsewhere" / "sub"
    elsewhere.mkdir(parents=True)
    (tmp_path / "shortcut").symlink_to(elsewhere)
    out = helper.save(doc, tmp_path / "shortcut" / ".." / "Budget.xlsx", source=original)
    assert out == tmp_path / "elsewhere" / "Budget.xlsx" and doc.stored == [out.as_uri()]
    assert original.read_bytes() == b"theirs"


def test_the_name_says_which_format_is_written():
    helper = office()
    assert helper._filter(Document(), Path("a.XLSX")) == "Calc MS Excel 2007 XML"
    assert helper._filter(Document(), Path("a.docx")) == "MS Word 2007 XML"
    for ending in (".docm", ".pptm"):      # a file with macros is saved with them
        assert "VBA" in helper._filter(Document(), Path("a" + ending))
    with pytest.raises(ValueError, match="openpyxl, keep_vba=True"):      # LibreOffice would break a workbook's
        helper._filter(Document(), Path("a.xlsm"))
    assert helper._filter(Document("com.sun.star.sheet.SpreadsheetDocument"), Path("a.pdf")) == "calc_pdf_Export"
    assert helper._filter(Document("com.sun.star.text.TextDocument"), Path("a.pdf")) == "writer_pdf_Export"
    with pytest.raises(ValueError, match="cannot save as .zip"):
        helper._filter(Document(), Path("a.zip"))


def test_libreoffice_is_handed_the_name_that_was_asked_for_in_the_folder_it_leads_to(tmp_path):
    (tmp_path / "store").mkdir()
    (tmp_path / "store" / "blob1").write_bytes(b"a,b")
    (tmp_path / "data.csv").symlink_to(tmp_path / "store" / "blob1")
    (tmp_path / "deep" / "er").mkdir(parents=True)
    (tmp_path / "shortcut").symlink_to(tmp_path / "deep" / "er")
    helper = office()
    assert helper._given(tmp_path / "data.csv").name == "data.csv"          # its ending says what it is
    assert helper._given(tmp_path / "shortcut" / ".." / "x.csv") == tmp_path / "deep" / "x.csv"


def test_what_libreoffice_left_running_is_found_by_its_profile(tmp_path):
    mark, theirs = (f"-env:UserInstallation={(tmp_path / name).as_uri()}" for name in ("mine", "another"))
    left, other = (subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", m]) for m in (mark, theirs))
    try:
        assert list(office()._left(mark)) == [left.pid]
    finally:
        for process in (left, other):
            process.kill()
            process.wait()


def test_opening_without_libreoffice_says_to_install_it(tmp_path, monkeypatch):
    helper = office()
    (tmp_path / "a.xlsx").write_bytes(b"x")
    monkeypatch.setattr(helper.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="LibreOffice is not installed"), helper.opened(tmp_path / "a.xlsx"):
        pass
    with pytest.raises(FileNotFoundError), helper.opened(tmp_path / "gone.xlsx"):
        pass
