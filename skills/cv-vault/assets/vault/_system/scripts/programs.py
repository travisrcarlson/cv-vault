#!/usr/bin/env python3
"""Find and run the free programs the other scripts use.

    python3 _system/scripts/programs.py      say which are here, and how to get the others
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


class Missing(RuntimeError):
    """A program that isn't installed."""


class Failed(RuntimeError):
    """A program that stopped with an error."""


PACKAGE = {  # program: (its name, how to get it)
    "pandoc": ("pandoc", "Mac: brew install pandoc. Linux: apt install pandoc. Windows: winget install JohnMacFarlane.Pandoc"),
    "soffice": ("LibreOffice", "Mac: brew install --cask libreoffice. Linux: apt install libreoffice-writer. Windows: winget install TheDocumentFoundation.LibreOffice"),
    "pdftotext": ("poppler", "Mac: brew install poppler. Linux: apt install poppler-utils. Windows: winget install oschwartz10612.Poppler"),
    "tesseract": ("tesseract", "Mac: brew install tesseract. Linux: apt install tesseract-ocr. Windows: winget install UB-Mannheim.TesseractOCR"),
}
PACKAGE["pdfinfo"] = PACKAGE["pdftoppm"] = PACKAGE["pdftotext"]
PARTS = {"pdftotext": ("pdftotext", "pdftoppm", "pdfinfo")}         # Git for Windows brings the first one alone
NEEDED_FOR = {"pandoc": "building Word and PDF files", "soffice": "building PDF files, and reading old Word files",
              "pdftotext": "reading PDF files, and checking them after they are built", "tesseract": "reading scans and photos of papers"}
ALSO = {  # where installers put programs without adding them to the path
    "soffice": ["/Applications/LibreOffice.app/Contents/MacOS/soffice", "%ProgramFiles%/LibreOffice/program/soffice.exe",
                "%ProgramFiles(x86)%/LibreOffice/program/soffice.exe"],
    "pandoc": ["%LOCALAPPDATA%/Pandoc/pandoc.exe", "%ProgramFiles%/Pandoc/pandoc.exe"],
    "tesseract": ["%ProgramFiles%/Tesseract-OCR/tesseract.exe"],
}


def _newest_path() -> str:
    """The folders with programs as the computer has them now. A terminal that was open before a program was installed
    still has the old list, and an app started from the Dock of a Mac may not know Homebrew's folders."""
    if sys.platform == "darwin":
        return "/opt/homebrew/bin:/usr/local/bin"
    if os.name != "nt":
        return ""
    import winreg
    found = []
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as place:
                found.append(os.path.expandvars(winreg.QueryValueEx(place, "Path")[0]))
        except OSError:                         # no such entry
            continue
    return os.pathsep.join(found)


def find(name: str) -> str | None:
    """The program's path, or None."""
    for candidate in (name, "libreoffice" if name == "soffice" else name):
        if found := shutil.which(candidate) or shutil.which(candidate, path=_newest_path()):
            return found
    for place in ALSO.get(name, []):
        path = Path(os.path.expandvars(place))
        if path.is_file():
            return str(path)
    return None


def missing(name: str) -> bool:
    """Is this program, or a part of it, not installed?"""
    return not all(find(part) for part in PARTS.get(name, (name,)))


def need(name: str) -> str:
    if found := find(name):
        return found
    title, how = PACKAGE[name]
    raise Missing(f"{title} isn't installed, and this step needs it. To get it: {how}")


def run(name: str, *args, timeout: int = 170) -> str:
    """Run a program and return what it printed. Raises Missing or Failed with a one-line reason."""
    try:
        done = subprocess.run([need(name), *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Failed(f"{PACKAGE[name][0]} took longer than {timeout} seconds") from None
    if done.returncode:
        raise Failed(f"{PACKAGE[name][0]} failed: {' '.join(done.stderr.split())[:400]}")
    return done.stdout


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if argv:
        print(__doc__)
        return 0 if argv[0] in ("-h", "--help") else 2
    for name, use in NEEDED_FOR.items():
        title, how = PACKAGE[name]
        print(f"{title}: " + (f"MISSING. Needed for {use}. To get it: {how}" if missing(name) else "here"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
