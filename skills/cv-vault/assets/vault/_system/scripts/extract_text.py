#!/usr/bin/env python3
"""The text of a document, for reading it into the vault.

    python3 _system/scripts/extract_text.py "<file>" [--pages N]

PDF with poppler, and by character recognition when the page is a scan. Word files with python-docx, older
Word, OpenDocument and RTF files with LibreOffice, pictures with tesseract. Says so when it finds no text.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import notes  # noqa: E402
import programs  # noqa: E402

IMAGES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif"}
OFFICE = {".doc", ".odt", ".rtf"}
PLAIN = {".txt", ".md", ".csv"}


def _ocr(image: Path) -> str:
    return programs.run("tesseract", image, "-", "--psm", "3")


def _pdf(path: Path, pages: int | None) -> str:
    last = ["-l", pages] if pages else []
    try:
        text = programs.run("pdftotext", "-enc", "UTF-8", "-layout", *last, path, "-")
    except programs.Failed:                 # a damaged text layer: read the page as a picture
        text = ""
    if len(text.strip()) >= 20:
        return text
    with tempfile.TemporaryDirectory() as tmp:
        programs.run("pdftoppm", "-r", "150", "-png", *last, path, f"{tmp}/p", timeout=300)
        return "\n".join(_ocr(image) for image in sorted(Path(tmp).glob("p*.png")))


def _docx(path: Path) -> str:
    import docx
    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        parts += [" | ".join(c.text for c in row.cells) for row in table.rows]
    return "\n".join(parts)


def _office(path: Path) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        programs.run("soffice", f"-env:UserInstallation={Path(tmp).as_uri()}/lo", "--headless", "--convert-to", "txt:Text",
                     "--outdir", tmp, path)
        out = list(Path(tmp).glob("*.txt"))
        return out[0].read_text(encoding="utf-8", errors="replace") if out else ""


def extract(path: Path, pages: int | None = None) -> str:
    """The document's text. Raises ValueError when it can't be read, programs.Missing when a program is needed."""
    path, ext = Path(path), Path(path).suffix.lower()
    if ext == ".pdf":
        text = _pdf(path, pages)
    elif ext == ".docx":
        text = _docx(path)
    elif ext in OFFICE:
        text = _office(path)
    elif ext in IMAGES:
        text = _ocr(path)
    elif ext in PLAIN:
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        raise ValueError(f"{path.name}: can't read {ext or 'this kind of'} files")
    if not text.strip():
        raise ValueError(f"{path.name}: no text found")
    return text


def main(argv: list[str]) -> int:
    notes.console()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    pages = int(argv[argv.index("--pages") + 1]) if "--pages" in argv else None
    try:
        print(extract(Path(argv[0]), pages))
    except (ValueError, OSError, programs.Missing, programs.Failed) as error:
        print(f"STOPPED: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
