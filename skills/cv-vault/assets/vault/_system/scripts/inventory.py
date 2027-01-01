#!/usr/bin/env python3
"""Find career documents in folders the owner names, and list them for the owner to approve.

    python3 _system/scripts/inventory.py "<folder>" ["<folder>" ...] [--limit 200] [--private-names]

It copies nothing. It writes `_system/ingest/Ingest list YYYY-MM-DD.md` to read and a .csv beside it for
copy_sources.py. Files whose names mark them as pay, tax, bank, medical or identity papers are never opened:
they are counted, and --private-names prints their names. A file whose name says nothing is opened only to
read its first page, and at most --limit of those. The owner's name comes from _system/settings.yaml.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Callable, Iterator, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import extract_text  # noqa: E402
import notes  # noqa: E402
import programs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
IMAGES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
DOCUMENTS = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".md"} | IMAGES
SKIP_DIRS = {"node_modules", "__pycache__", "site-packages", "venv", "AppData", "Library"}

# Words in a file's name. _ and - count as spaces.
NEVER = re.compile(
    r"\bpay ?(slip|sheet|stub|check|cheque|roll|statement)s?\b|\bsalar(y|ies)\b|\bwages?\b|\bp(45|60|11d)\b|\bw ?2\b|\b1099\b|\bt4\b|\btax(es)?\b|\bhmrc\b"
    r"|\binvoices?\b|\breceipts?\b|\bexpenses?\b|\bbank\b|\bmortgage\b|\bloan\b|\binsurance\b|\bpension\b|\btenancy\b|\blease\b"
    r"|\bpassport\b|\bvisa\b|\bid card\b|\bidentity\b|\bdriv(er s|ers|ing) licen[cs]e\b|\b(birth|marriage|death|divorce|adoption)\b|\bimmigration\b"
    r"|\bresiden(ce|t) permit\b|\bnational insurance\b|\bsocial security\b|\bcriminal\b|\bdbs\b"
    r"|\bmedical\b|\bmedication\b|\bvaccin\w*|\bcovid\b|\bprescription\b|\bpatient\b|\bhospital\b|\bblood\b|\bdental\b|\b(sick|fit) note\b"
    r"|\bpasswords?\b|\brecovery (codes?|keys?)\b|\bprobate\b|\blast will\b", re.I)
CV = re.compile(r"\b(cv|resume|résumé|curriculum vitae)s?\b", re.I)
COVER = re.compile(r"\bcover(ing)? ?letters?\b|\bmotivation letter\b|\bpersonal statement\b", re.I)
CERT = re.compile(r"\bcert(ificate|ification|s)?s?\b|\bdiploma\b|\btranscript\b|\blicen[cs]e\b|\bdegree\b|\baccreditation\b|\bcompletion\b|\benrol?l?ment\b", re.I)
RECORD = re.compile(r"\bcontract\b|\boffer( letter)?\b|\bappointment letter\b|\bletter of appointment\b|\b(service|personnel|training) record\b"
                    r"|\bjob description\b|\b(statement|certificate) of service\b|\bemployment (letter|verification)\b", re.I)
LETTER = re.compile(r"\breferences?\b|\brecommendation\b|\btestimonial\b|\breferee\b", re.I)
FORM = re.compile(r"\bapplication ?form\b|\bjob application\b|\bquestionnaire\b", re.I)
OWN = re.compile(r"\bautobiograph\w*|\bappraisal\b|\bperformance review\b|\bself (assessment|review)\b|\bcareer (history|summary|notes)\b|\blinkedin\b", re.I)

# Words on a file's first page.
PRIVATE_TEXT = re.compile(
    r"vaccin|covid|\bpatient\b|diagnos|prescription|medical (certificate|report|record|history|examination)|fit for work|sick leave"
    r"|(gross|net|total) pay|payslip|tax (return|credit|code|year)|sort code|\biban\b|account balance|passport (no|number)|national insurance (no|number)"
    r"|social security (no|number)|tenancy agreement", re.I)
CERT_TEXT = re.compile(
    r"this (is to )?certif|certificate of|certifies|certified that|has (successfully )?(completed|passed|been awarded)|successfully completed|presented to|awarded to"
    r"|is hereby awarded|confers|in recognition|diploma|statement of (accomplishment|completion|results)|transcript of (records|results)|academic transcript"
    r"|enrol?l?ment|enrolled (on|in)|is a registered student", re.I)
RECORD_TEXT = re.compile(r"contract of employment|employment (contract|agreement)|offer (letter|of employment)|pleased to offer you|letter of appointment|you (will be|are|were) (employed|appointed)"
                         r"|personnel record|service record|job description|terms and conditions of employment", re.I)
CV_TEXT = re.compile(r"curriculum vitae|(professional|work|employment) (experience|history)|career history", re.I)
LETTER_TEXT = re.compile(r"letter of (reference|recommendation)|to whom it may concern|(reference|recommend\w*) (for|her|him|them)|worked (for|with) (me|us)|pleasure to recommend", re.I)
COVER_TEXT = re.compile(r"dear (hiring|sir|madam|recruit|selection)|apply for the (post|position|role)|application for the (post|position|role)", re.I)

FOLDER = {"certificate": "certificates", "record": "records", "letter": "letters", "cv": "cvs",
          "cover letter": "cover-letters", "form": "forms", "own notes": "own-notes"}


class Item(NamedTuple):
    path: Path
    rel: str                # the folder's name and the path inside it
    sha256: str
    size: int
    category: str           # a key of FOLDER
    action: str             # copy | unsure | duplicate | unreadable
    target: str             # where in the vault it goes, for copy and unsure
    reason: str


class Found(NamedTuple):
    items: list[Item]
    left_out: Counter       # why: how many
    private: list[str]      # papers left out by name
    others: list[str] = []  # files that are not about the owner's career


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def first_text(path: Path, limit: int = 3000) -> str:
    """The start of page 1, or '' when nothing can be read."""
    try:
        return " ".join(extract_text.extract(path, 1).split())[:limit]
    except Exception:
        return ""


# ---------------------------------------------------------------- whose document is it

def plain(text: str) -> str:
    """Small letters without accents; every sign becomes a space."""
    text = unicodedata.normalize("NFKD", text)
    return " ".join(re.sub(r"[\W_]+", " ", "".join(c for c in text if not unicodedata.combining(c))).casefold().split())


def names_owner(text: str, names: list[str]) -> bool:
    """Does the text hold one of the owner's names? The first name may be an initial, and the order may be turned round."""
    words = f" {plain(text)} "
    for name in names:
        parts = plain(name).split()
        if not parts:
            continue
        first, last = parts[0], parts[-1]
        if f" {last} " not in words:
            continue
        if len(parts) == 1 or f" {first} " in words or re.search(rf" {first[0]}( [a-z])* {last} | {last} {first[0]} ", words):
            return True
    return False


# ---------------------------------------------------------------- what kind of document is it

def spaced(name: str) -> str:
    """A file name without its ending, with _ - . and %20 as spaces. runTogetherWords and CV2023 are split; P60 is not."""
    stem = re.sub(r"%20", " ", name.rsplit(".", 1)[0])
    stem = re.sub(r"(?<=[a-zé])(?=[A-Z])|(?<=[A-Za-z]{2})(?=\d)", " ", stem)
    return re.sub(r"[_\-.]+", " ", stem)


def by_name(words: str) -> str:
    for category, rx in (("cover letter", COVER), ("form", FORM), ("cv", CV), ("record", RECORD), ("letter", LETTER), ("certificate", CERT), ("own notes", OWN)):
        if rx.search(words):
            return category
    return ""


def by_text(text: str) -> str:
    for category, rx in (("record", RECORD_TEXT), ("certificate", CERT_TEXT), ("cover letter", COVER_TEXT), ("letter", LETTER_TEXT), ("cv", CV_TEXT)):
        if rx.search(text):
            return category
    return ""


def classify(path: Path, names: list[str], text: str) -> tuple[str, str, str]:
    """(category, action, reason) for a file that may be opened; category '' means it isn't about a career."""
    words = spaced(path.name)
    category, mine = by_name(words), names_owner(text, names)
    if PRIVATE_TEXT.search(text):
        return "", "private", ""
    if not category:
        category = by_text(text)
        if not category or not mine:
            return "", "other", ""
        return category, "copy", f"its first page reads as your {category}"
    if mine:
        if category == "record" and not RECORD_TEXT.search(text):
            return category, "unsure", "named like a work record, but its first page doesn't read like one"
        return category, "copy", ""
    if names_owner(words, names):
        return category, "copy", "" if text else "named as yours; its text couldn't be read"
    if not text:
        return category, "unsure", "its text couldn't be read, and its name doesn't say whose it is"
    return category, "unsure", "your name isn't on its first page"


# ---------------------------------------------------------------- the search

_COPY_SUFFIX = re.compile(r"(\s*\(\d+\)|\s+-\s+(Copy|\d+)|\s+copy)+$", re.I)


def _order(path: Path) -> tuple:
    """Folder by folder; inside a folder, names without a copy suffix such as ' (1)' first, so that of two
    identical files the one with the clean name is copied."""
    return path.parent.parts, bool(_COPY_SUFFIX.search(path.stem)), path.name


def candidates(source: Path) -> Iterator[Path]:
    found: list[Path] = []
    for folder, dirs, files in os.walk(source):
        here = Path(folder)
        if (here / "_system" / "cv-vault.yaml").is_file():          # a vault, this one or another
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith((".", "$")))
        found += [here / f for f in files if Path(f).suffix.lower() in DOCUMENTS and not f.startswith(("~$", "."))]
    return iter(sorted(found, key=_order))


def target_for(category: str, name: str) -> str:
    return f"raw/{FOLDER[category]}/{re.sub(r'[#^|]', '-', name).replace('[', '(').replace(']', ')')}"       # signs that break links


def scan(sources: list[Path], names: list[str], pinned: dict[str, str] | None = None,
         reader: Callable[[Path], str] = first_text, read_limit: int = 200) -> Found:
    """Sort the documents in `sources`. `pinned` maps SHA-256 to raw path for content already in the vault."""
    pinned = pinned or {}
    items: list[Item] = []
    left_out, private, others = Counter(), [], []
    first_by_hash: dict[str, str] = {}
    taken = {target.lower() for target in pinned.values()}
    opened = 0
    for source in sources:
        source = Path(source)
        for path in candidates(source):
            words = spaced(path.name)
            rel = "/".join((source.name, *path.relative_to(source).parts))
            named = by_name(words)
            if NEVER.search(words) and named not in ("cv", "cover letter"):
                left_out["private papers, by their names (never opened)"] += 1
                private.append(rel)
                continue
            if not named:
                if path.suffix.lower() in IMAGES:
                    left_out["pictures with nothing in their names"] += 1
                    continue
                if opened >= read_limit:
                    left_out[f"not opened, because {read_limit} files with nothing in their names had been"] += 1
                    continue
                opened += 1
            try:
                digest, size = sha256(path), path.stat().st_size
            except OSError:
                items.append(Item(path, rel, "", 0, named or "?", "unreadable", "", "couldn't be read here; it may exist only online"))
                continue
            if digest in pinned:
                left_out["already in the vault"] += 1
                continue
            if digest in first_by_hash:
                original = first_by_hash[digest]
                same = _COPY_SUFFIX.sub("", spaced(Path(original).name)).strip().lower() == _COPY_SUFFIX.sub("", spaced(path.name)).strip().lower()
                items.append(Item(path, rel, digest, size, named or "?", "duplicate", "",
                                  f"same file as {original}" + ("" if same else ". The names differ, so one may be mislabelled")))
                continue
            text = reader(path)
            category, action, reason = classify(path, names, text)
            if action == "private":
                left_out["private papers, by their first page"] += 1
                continue
            if not category and (text or path.suffix.lower() in extract_text.PLAIN):
                others.append(rel)
                continue
            if not category:                            # a scan, perhaps, where the program that reads scans is missing
                first_by_hash[digest] = rel
                items.append(Item(path, rel, digest, size, "?", "unreadable", "", "no text could be read, and its name doesn't say what it is"))
                continue
            target, n = target_for(category, path.name), 2
            while target.lower() in taken:
                target, n = target_for(category, f"{path.stem} - {n}{path.suffix}"), n + 1
            taken.add(target.lower())
            first_by_hash[digest] = rel
            items.append(Item(path, rel, digest, size, category, action, target, reason))
    if others:
        left_out["not about your career"] = len(others)
    return Found(items, left_out, private, others)


# ---------------------------------------------------------------- the list

COLUMNS = ["number", "action", "category", "target", "reason", "rel", "sha256", "size", "source"]


def write_list(found: Found, folder: Path, day: str | None = None) -> tuple[Path, Path]:
    """Write the list to read and the list for copy_sources.py. A second list on one day gets a number."""
    day = day or dt.date.today().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    md, n = folder / f"Ingest list {day}.md", 2
    while md.exists():
        md, n = folder / f"Ingest list {day} - {n}.md", n + 1
    numbered = {a: [] for a in ("copy", "unsure", "duplicate", "unreadable")}
    for number, item in enumerate(sorted(found.items, key=lambda i: (list(numbered).index(i.action), i.category, i.rel.lower())), 1):
        numbered[item.action].append((number, item))
    with md.with_suffix(".csv").open("w", newline="", encoding="utf-8") as f:
        f.write("# approved: no\n")
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for action, rows in numbered.items():
            w.writerows([number, action, i.category, i.target, i.reason, i.rel, i.sha256, i.size, str(i.path)] for number, i in rows)
    lines = [f"# Documents found, {day}", "", "Nothing is copied until you say yes. Name the numbers to leave out, and the numbers under "
             "\"Not sure\" that should come in.", ""]
    for action, title in (("copy", "To copy"), ("unsure", "Not sure"), ("duplicate", "The same file again"), ("unreadable", "Could not be read")):
        if numbered[action]:
            lines += [f"## {title} ({len(numbered[action])})", "", "| No. | File | Kind | Note |", "|---|---|---|---|"]
            lines += [f"| {number} | {i.rel.replace('|', '-')} | {i.category} | {i.reason} |" for number, i in numbered[action]] + [""]
    if found.left_out:
        lines += ["## Left out", ""] + [f"- {count} {why}" for why, count in found.left_out.most_common()] + [""]
    if found.others:
        more = [f"- and {len(found.others) - 100} more"] if len(found.others) > 100 else []
        lines += ["Not about your career, so not listed above. If one belongs in the vault after all, it can be filed by itself:", ""]
        lines += [f"- {rel}" for rel in found.others[:100]] + more + [""]
    md.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return md, md.with_suffix(".csv")


def in_vault(root: Path) -> dict[str, str]:
    manifest = root / "raw" / "manifest.csv"
    if not manifest.exists():
        return {}
    with manifest.open(newline="", encoding="utf-8") as f:
        return {r["sha256"]: r["raw_path"] for r in csv.DictReader(f)}


def main(argv: list[str] | None = None) -> int:
    notes.console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--limit", type=int, default=200, help="files with nothing in their names to open, at most")
    ap.add_argument("--private-names", action="store_true", help="print the names of the private papers that were left out")
    args = ap.parse_args(argv)
    settings = notes.load_settings(ROOT)
    names = [n for n in (settings["name"], settings["name-on-cv"], *settings["other-names"]) if n]
    if not names:
        print("STOPPED: fill in name in _system/settings.yaml first, so that other people's papers can be told apart.")
        return 1
    if missing := [str(f) for f in args.folders if not f.is_dir()]:
        print(f"STOPPED: no such folder: {', '.join(missing)}")
        return 1
    found = scan([f.resolve() for f in args.folders], names, in_vault(ROOT), read_limit=args.limit)
    md, _ = write_list(found, ROOT / "_system" / "ingest")
    counts = Counter(i.action for i in found.items)
    print(f"{counts['copy']} to copy, {counts['unsure']} not sure, {counts['duplicate']} the same file again, {counts['unreadable']} unreadable")
    for why, count in found.left_out.most_common():
        print(f"left out: {count} {why}")
    stuck = {i.path.suffix.lower() for i in found.items if i.action == "unreadable" or "couldn't be read" in i.reason}
    for program, endings in (("pdftotext", {".pdf"}), ("tesseract", {".pdf"} | IMAGES), ("soffice", extract_text.OFFICE)):
        if stuck & endings and not programs.find(program):
            title, how = programs.PACKAGE[program]
            print(f"{title} isn't installed here, and some of these files need it. With it, make the list again. To get it: {how}")
    if args.private_names:
        print("\n".join(f"private: {rel}" for rel in found.private))
    print(f"The list: {md.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
