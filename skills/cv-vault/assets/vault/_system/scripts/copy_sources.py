#!/usr/bin/env python3
"""Copy documents into raw/ and record each one, with its checksum, in raw/manifest.csv.

    python3 _system/scripts/copy_sources.py list "<Ingest list.csv>" --approved-by "Robin, 2 January 2027" [--leave-out 3,7] [--also 12]
    python3 _system/scripts/copy_sources.py file "<file>" <folder in raw/>

`list` copies what the owner approved from a list made by inventory.py: everything under "To copy" except the
numbers in --leave-out, plus the numbers in --also from under "Not sure". `file` files one document, such as
one dropped in raw/inbox. Sources outside the vault are only read. Content already in raw/ is never copied twice.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import notes  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RANKS = {"certificates": 1, "records": 1, "letters": 2, "cvs": 4, "cover-letters": 4, "forms": 4, "own-notes": 4}
MANIFEST_FIELDS = ["raw_path", "sha256", "source_path", "copied", "rank"]


class AlreadyThere(ValueError):
    """The same content is in raw/ already."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(root: Path) -> dict[str, dict]:
    manifest = root / "raw" / "manifest.csv"
    if not manifest.exists():
        return {}
    with manifest.open(newline="", encoding="utf-8") as f:
        return {row["raw_path"]: row for row in csv.DictReader(f)}


def _record(root: Path, target: str, digest: str, source: str) -> None:
    manifest = root / "raw" / "manifest.csv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    new = not manifest.exists()
    with manifest.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"raw_path": target, "sha256": digest, "source_path": source,
                    "copied": dt.date.today().isoformat(), "rank": RANKS[target.split("/")[1]]})


def copy_approved(list_csv: Path, root: Path, approved_by: str, leave_out: tuple[int, ...] = (), also: tuple[int, ...] = (),
                  batch: int = 50, pause: float = 2.0) -> int:
    """Copy the approved rows into the vault at `root`; return how many were copied. A pause after every
    `batch` files gives a sync service time to keep up."""
    if not approved_by.strip():
        raise PermissionError("say who approved the list, and when")
    first, *lines = list_csv.read_text(encoding="utf-8").splitlines()
    rows = list(csv.DictReader(lines))
    by_number = {int(r["number"]): r for r in rows}
    if odd := [n for n in (*leave_out, *also) if n not in by_number]:
        raise ValueError(f"not on the list: {', '.join(map(str, odd))}")
    if odd := [n for n in also if by_number[n]["action"] not in ("unsure", "copy")]:
        raise ValueError(f"only numbers under Not sure can be added, not {', '.join(map(str, odd))}. File any other paper by itself, with: copy_sources.py file")
    wanted = [r for n, r in by_number.items() if n not in leave_out and (r["action"] == "copy" or n in also)]
    have = {r["sha256"] for r in load_manifest(root).values()}
    copied = 0
    for row in wanted:
        if row["sha256"] in have:
            continue
        source, target = Path(row["source"]), root / row["target"]
        if target.exists():
            raise FileExistsError(f"{row['target']} is there already, with other content")
        if sha256(source) != row["sha256"]:
            raise IOError(f"{row['rel']} changed after the list was made: make the list again")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        _record(root, row["target"], row["sha256"], row["source"])
        have.add(row["sha256"])
        copied += 1
        if copied % batch == 0:
            time.sleep(pause)
    list_csv.write_text("\n".join([f"# approved: yes | {approved_by}", *lines]) + "\n", encoding="utf-8", newline="\n")
    return copied


def file_one(path: Path, folder: str, root: Path = ROOT) -> str:
    """Put one document into raw/<folder>/ and return its raw path. A file in raw/inbox is moved; any other is copied."""
    path = Path(path)
    if folder not in RANKS:
        raise ValueError(f"{folder} is not one of {', '.join(RANKS)}")
    digest = sha256(path)
    for raw_path, row in load_manifest(root).items():
        if row["sha256"] == digest:
            raise AlreadyThere(f"{path.name} is in the vault already, as {raw_path}")
    name = re.sub(r"[#^|]", "-", path.name).replace("[", "(").replace("]", ")")
    target, n = f"raw/{folder}/{name}", 2
    while (root / target).exists():
        target, n = f"raw/{folder}/{Path(name).stem} - {n}{path.suffix}", n + 1
    (root / target).parent.mkdir(parents=True, exist_ok=True)
    source = str(path.resolve())
    if (root / "raw" / "inbox").resolve() in path.resolve().parents:
        path.replace(root / target)
        source = "raw/inbox"
    else:
        shutil.copyfile(path, root / target)
    _record(root, target, digest, source)
    return target


def _numbers(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text))


def main(argv: list[str] | None = None) -> int:
    notes.console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    do = ap.add_subparsers(dest="do", required=True)
    lst = do.add_parser("list", help="copy what the owner approved from an ingest list")
    lst.add_argument("list_csv", type=Path)
    lst.add_argument("--approved-by", required=True, help='who said yes, and when: "Robin, 2 January 2027"')
    lst.add_argument("--leave-out", type=_numbers, default=(), help="numbers not to copy: 3,7")
    lst.add_argument("--also", type=_numbers, default=(), help='numbers from "Not sure" to copy: 12,14')
    one = do.add_parser("file", help="file one document")
    one.add_argument("path", type=Path)
    one.add_argument("folder", choices=list(RANKS))
    args = ap.parse_args(argv)
    try:
        if args.do == "list":
            print(f"copied {copy_approved(args.list_csv, ROOT, args.approved_by, args.leave_out, args.also)}")
        else:
            print(f"filed as {file_one(args.path, args.folder)}")
    except (OSError, ValueError) as error:
        print(f"STOPPED: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
