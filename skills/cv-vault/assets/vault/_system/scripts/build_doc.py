#!/usr/bin/env python3
"""Build a Word and a PDF file from a CV or letter written as plain text.

    python3 _system/scripts/build_doc.py "<file.md>" [--max-pages N] [--no-ats]

The files go beside the text. `type: letter` in the front matter gives the largest text that still fits the page.
`type: text`, for form answers and the like, gets its date and no Word or PDF file.
Stops, and builds nothing, if the page limit is passed, if the text still holds an open question, a conflict note
or a [[link]], or if it has a table, which application software misreads (--no-ats allows tables).
Without pandoc the text is checked and dated, and its files wait. Without LibreOffice or poppler it makes the Word
file only, and can't count the pages.
Name, page size and limits come from _system/settings.yaml; a max-pages in the front matter comes first.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import notes  # noqa: E402
import programs  # noqa: E402

try:
    import docx
    from docx.oxml.ns import qn
    from docx.shared import Cm, Mm, Pt
except ModuleNotFoundError:
    raise SystemExit("This needs the Python package python-docx. Install it with: python3 -m pip install python-docx")

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "_system" / "templates" / "CV reference.docx"
PAGES = {"a4": (210, 297), "letter": (215.9, 279.4)}        # millimetres
LETTER_SIZES = (11.5, 11, 10.5, 10)
FRONT = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)
TABLE = re.compile(r"(?m)^.*\|.*\n(?=[ |:-]*\|)(?=[ |:-]*---)[ |:-]+$")


class BuildError(RuntimeError):
    pass


class BuildResult(NamedTuple):
    docx: Path | None
    pdf: Path | None
    pages: int              # 0 when nobody could count them
    size: str
    tables: int
    limit: int | None = None
    waits: str = ""         # the program that is missing, when a file couldn't be made


# ---------------------------------------------------------------- changes to the Word file

def _bullets(document):
    """Half of pandoc's indent, and a real bullet: pandoc's is a symbol-font code that application software
    reads as an unknown character."""
    try:
        numbering = document.part.numbering_part.element
    except (KeyError, NotImplementedError):
        return
    for level in numbering.iter(qn("w:lvl")):
        text = level.find(qn("w:lvlText"))
        if text is not None and re.search("[\ue000-\uf8ff]", text.get(qn("w:val")) or ""):
            text.set(qn("w:val"), "\u2022")
            for fonts in level.iter(qn("w:rFonts")):
                for key in list(fonts.attrib):
                    del fonts.attrib[key]
                for key in ("w:ascii", "w:hAnsi", "w:cs"):
                    fonts.set(qn(key), "Calibri")
    for indent in numbering.iter(qn("w:ind")):
        left = int(indent.get(qn("w:left"), 0))
        if left:
            indent.set(qn("w:left"), str(left // 2))
            indent.set(qn("w:hanging"), "240")


def _keep_jobs_together(document):
    """A job title, its employer line and the first bullet stay on one page."""
    for a, b in zip(document.paragraphs, document.paragraphs[1:]):
        if a.style.name == "Heading 3" and b.style.name != "Compact":
            b.paragraph_format.keep_with_next = True


def _page(document, size: str):
    width, height = PAGES[size]
    for section in document.sections:
        section.page_width, section.page_height = Mm(width), Mm(height)


def _letter(document, size: float):
    """Letters are short, so they can have larger text, more space between paragraphs and wider margins than a CV."""
    for name in ("Normal", "Body Text", "First Paragraph"):
        document.styles[name].font.size = Pt(size)
    for name in ("Body Text", "First Paragraph"):
        document.styles[name].paragraph_format.space_after = Pt(8 if size >= 11 else 5)
    for section in document.sections:
        section.left_margin = section.right_margin = Cm(2.2 if size >= 11 else 1.8)
        section.top_margin = section.bottom_margin = Cm(1.8)


def _details(document, name: str, stem: str):
    """The title and author that application software and browser tabs show."""
    kind = "CV" if re.search(r"\bCV\b", stem) else "Resume" if re.search(r"(?i)\br[ée]sum[ée]\b", stem) else "Letter" if "letter" in stem.lower() else stem
    document.core_properties.title, document.core_properties.author = f"{name} - {kind}", name


def _print_font() -> str:
    """Carlito is the free font with Calibri's widths. Where it's missing, Calibri itself is used."""
    try:
        import subprocess
        fonts = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return "Calibri"
    return "Carlito" if "Carlito" in fonts else "Calibri"


def _no_ligatures(source: Path, target: Path, font: str = "Carlito"):
    """A copy for the PDF with joined letters (ffi, tt) off: some application systems drop them and read "Ofcer"."""
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item)
            if item.filename in ("word/styles.xml", "word/document.xml", "word/numbering.xml") or item.filename.startswith("word/theme/"):
                data = re.sub(r'"Calibri(?: Light)?"', f'"{font}:-liga"', data.decode("utf-8")).encode("utf-8")
            zout.writestr(item, data)


# ---------------------------------------------------------------- building

def _missing(*names: str) -> str:
    """Which of these programs isn't installed, and how to get it. Nothing if all are."""
    for name in names:
        try:
            programs.need(name)
        except programs.Missing as error:
            return str(error)
    return ""


def _stamp(md: Path, raw: str, kind: str, root: Path, made: tuple[str, ...] = ()) -> None:
    """Write today's date as `built` in a CV, letter or text, and remember what its notes said, so that the checks
    can tell when it has gone stale."""
    if kind not in ("cv", "letter", "text"):
        return
    today, head = dt.date.today().isoformat(), FRONT.match(raw).group(0)
    new = re.sub(r"(?m)^built:.*$", f"built: {today}", head, count=1) if re.search(r"(?m)^built:", head) else \
        re.sub(r"(?m)^(type:.*)$", rf"\1\nbuilt: {today}", head, count=1)
    if new != head:
        md.write_text(new + raw[len(head):], encoding="utf-8", newline="\n")
    notes.remember_build(md, root, made)


def build(md: Path, max_pages: int | None = None, ats: bool = True, root: Path = ROOT) -> BuildResult:
    md, settings = Path(md), notes.load_settings(root)
    raw = md.read_text(encoding="utf-8")
    fields, _ = notes.read_note(md)
    text, kind = FRONT.sub("", raw, count=1), fields.get("type") or ""
    size = str(settings["page"]).lower()
    if size not in PAGES:
        raise BuildError(f"page in _system/settings.yaml is {settings['page']!r}, not A4 or Letter")
    if re.search(r"^> \[!(question|warning)\]", text, re.M):
        raise BuildError(f"{md.name}: still has an open question or a conflict note")
    if "[[" in text:
        raise BuildError(f"{md.name}: still has a [[link]] to a note")
    if kind == "text":
        _stamp(md, raw, kind, root)
        return BuildResult(None, None, 0, "", 0)
    letter = kind == "letter"
    limit = max_pages or fields.get("max-pages") or (settings["letter"]["max-pages"] if letter else settings["cv"]["max-pages"] if kind == "cv" else None)
    heading = re.search(r"^# (.+)$", text, re.M)
    name = settings["name"] or (heading.group(1).strip() if heading else md.stem)
    limit = int(limit) if limit else None
    if waits := _missing("pandoc"):
        if ats and TABLE.search(text):
            raise BuildError(f"{md.name}: has a table, which application software misreads")
        _stamp(md, raw, kind, root)
        return BuildResult(None, None, 0, "", 0, limit, waits)
    waits = _missing("soffice", "pdfinfo")                      # without these there is no PDF, and no page count
    word, pdf, pages = md.with_suffix(".docx"), md.with_suffix(".pdf"), 0
    try:
        with tempfile.TemporaryDirectory() as tmp:          # build outside the vault; only a good result is copied in
            t = Path(tmp)
            (t / "in.md").write_text(text, encoding="utf-8", newline="\n")
            font = _print_font()
            for points in (None,) if not letter else LETTER_SIZES if not waits else (11,):
                programs.run("pandoc", t / "in.md", "-f", "markdown-auto_identifiers", "--reference-doc", TEMPLATE, "-o", t / "out.docx")
                document = docx.Document(str(t / "out.docx"))
                _bullets(document)
                _keep_jobs_together(document)
                _page(document, size)
                _details(document, name, md.stem)
                if points:
                    _letter(document, points)
                document.save(str(t / "out.docx"))
                if waits:
                    break
                _no_ligatures(t / "out.docx", t / "print.docx", font)
                programs.run("soffice", f"-env:UserInstallation={t.as_uri()}/lo", "--headless", "--convert-to", "pdf", "--outdir", t, t / "print.docx")
                if not (t / "print.pdf").is_file():
                    raise BuildError("LibreOffice made no PDF. Close any open LibreOffice window and try again")
                (t / "print.pdf").replace(t / "out.pdf")
                info = programs.run("pdfinfo", t / "out.pdf")
                pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
                if not limit or pages <= limit:
                    break
            tables = len(docx.Document(str(t / "out.docx")).tables)
            if ats and tables:
                raise BuildError(f"{md.name}: has {tables} table(s), which application software misreads")
            if limit and pages > limit:
                raise BuildError(f"{md.name}: {pages} pages, and the limit is {limit}. Cut words rather than shrink the text")
            shutil.copyfile(t / "out.docx", word)
            if not waits:
                shutil.copyfile(t / "out.pdf", pdf)
    except (programs.Missing, programs.Failed) as error:
        raise BuildError(str(error)) from None
    _stamp(md, raw, kind, root, (".docx",) if waits else (".docx", ".pdf"))
    return BuildResult(word, None if waits else pdf, pages, "A4" if size == "a4" else "Letter", tables, limit, waits)


def main() -> int:
    notes.console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("md", type=Path)
    ap.add_argument("--max-pages", type=int)
    ap.add_argument("--no-ats", action="store_true")
    a = ap.parse_args()
    try:
        r = build(a.md, a.max_pages, not a.no_ats)
    except (BuildError, OSError) as error:
        print(f"STOPPED: {error}")
        return 1
    if r.pdf:
        print(f"{r.docx.name} and {r.pdf.name}: {r.pages} page(s), {r.size}")
    elif r.docx:
        print(f"{r.docx.name}: made, but there is no PDF, and nobody counted the pages."
              + (f" Look at it in Word: the limit is {r.limit} page(s)." if r.limit else "") + f" {r.waits}")
    elif r.waits:
        print(f"{a.md.name}: checked and dated, but there is no Word or PDF file yet. {r.waits}")
        return 1
    else:
        print(f"{a.md.name}: dated. A text needs no Word or PDF file")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
