#!/usr/bin/env python3
"""Make a CV vault, or bring an old one up to date.

    python3 make_vault.py new "<folder>" [--name "Robin Ashdown"] [--page A4|Letter] [--spelling British]
    python3 make_vault.py update "<folder>"
    python3 make_vault.py version ["<folder>"]

`new` never writes over a file: a folder that is a vault already, or that holds a file the vault needs, is refused.
`update` replaces only what belongs to the skill: the scripts, the rules, the field list and CLAUDE.md. Notes,
settings, views, templates and _system/my-rules.md are left alone. A skill file the owner has changed is first
copied to _system/replaced/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
STARTER, RULES = SKILL / "assets" / "vault", SKILL / "references"
MARK, RECORD = "_system/cv-vault.yaml", "_system/state/managed.json"
SHARED = "<!-- Everything below is also each vault's CLAUDE.md -->"
ONLY_IN_SKILL = {"setup.md"}


class VaultError(RuntimeError):
    pass


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def managed(rel: str) -> bool:
    """Whether the file belongs to the skill, so that an update replaces it."""
    return rel in ("CLAUDE.md", "AGENTS.md", MARK, "_system/schema.yaml") or rel.startswith(("_system/scripts/", "_system/rules/"))


def version_of(folder: Path | None = None) -> str:
    """The version of a vault, or of this skill when no folder is given."""
    path = (folder or STARTER) / MARK
    if not path.is_file():
        raise VaultError(f"{folder} is not a CV vault: it has no {MARK}")
    return re.search(r"(?m)^version:\s*(\S+)", path.read_text(encoding="utf-8")).group(1)


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def contents(name: str = "", page: str = "A4", spelling: str = "British") -> dict[str, bytes]:
    """Every file of a new vault: its path inside the vault, and what is in it."""
    files = {p.relative_to(STARTER).as_posix(): p.read_bytes() for p in sorted(STARTER.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts}
    files |= {f"_system/rules/{p.name}": p.read_bytes() for p in sorted(RULES.glob("*.md")) if p.name not in ONLY_IN_SKILL}
    shared = (SKILL / "SKILL.md").read_text(encoding="utf-8").split(SHARED, 1)[1].strip().replace("](references/", "](_system/rules/")
    fill = {"{{rules}}": shared, "{{date}}": dt.date.today().isoformat(), "{{version}}": version_of()}
    for rel, data in files.items():
        if rel.endswith(".md") and not rel.startswith(("_system/templates/", "_system/rules/")):
            text = data.decode("utf-8")
            for mark, value in fill.items():
                text = text.replace(mark, value)
            files[rel] = text.encode("utf-8")
    settings = files["_system/settings.yaml"].decode("utf-8")
    for key, value in (("name", name), ("page", page), ("spelling", spelling)):
        if value:
            settings = re.sub(rf"(?m)^{key}:[^#\n]*", lambda m: f"{key}: {json.dumps(value, ensure_ascii=False) if key == 'name' else value}".ljust(len(m.group(0)) - 1) + " ", settings, count=1)
    files["_system/settings.yaml"] = settings.encode("utf-8")
    return files


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _vault_script(folder: Path, name: str):
    """One of the vault's own scripts, as a module."""
    scripts = str(folder / "_system" / "scripts")
    kept, before = {m: sys.modules.pop(m) for m in ("notes", "programs") if m in sys.modules}, sys.dont_write_bytecode
    sys.path.insert(0, scripts)
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(f"vault_{name}", folder / "_system" / "scripts" / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(scripts)
        sys.dont_write_bytecode = before
        sys.modules.update(kept)


def new(folder: Path, name: str = "", page: str = "A4", spelling: str = "British") -> list[str]:
    """Make a vault in `folder` and return the files written. Writes nothing if the folder can't take one."""
    folder = Path(folder)
    if (folder / MARK).is_file():
        raise VaultError(f"{folder} is a CV vault already, version {version_of(folder)}. To refresh its scripts and rules, use: update")
    if page.lower() not in ("a4", "letter"):
        raise VaultError(f"page is A4 or Letter, not {page}")
    files = contents(name, {"a4": "A4", "letter": "Letter"}[page.lower()], spelling)
    if clash := sorted(rel for rel in files if (folder / rel).exists()):
        raise VaultError(f"{folder} already has {', '.join(clash[:3])}{' and more' if len(clash) > 3 else ''}. Choose an empty folder. Nothing was written")
    for rel, data in files.items():
        _write(folder / rel, data)
    _remember(folder, files)
    check = _vault_script(folder, "vault_check")
    check.check_structure(folder, make=True)
    check.notes.rebuild_index(folder)
    return sorted(files)


def _remember(folder: Path, files: dict[str, bytes]) -> None:
    record = {"version": version_of(folder), "made": sorted(files), "managed": {rel: _sha(data) for rel, data in files.items() if managed(rel)}}
    _write(folder / RECORD, json.dumps(record, indent=1).encode("utf-8"))


def update(folder: Path) -> dict[str, list[str]]:
    """Bring the skill's own files in a vault up to date, and add starter files that are new since it was made."""
    folder = Path(folder)
    if _number(version_of(folder)) > _number(version_of()):
        raise VaultError(f"{folder} has version {version_of(folder)}, which is newer than this skill ({version_of()}). Update the skill first. Nothing was changed")
    path = folder / RECORD
    before = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"made": [], "managed": {}}
    files, done = contents(), {"replaced": [], "added": [], "kept_copy": []}
    for rel, data in files.items():
        here = folder / rel
        if not here.exists():
            if managed(rel) or (before["made"] and rel not in before["made"]):
                _write(here, data)
                done["added"].append(rel)
        elif managed(rel) and here.read_bytes() != data:
            if before["managed"].get(rel) != _sha(here.read_bytes()) and rel != MARK:
                _write(folder / "_system" / "replaced" / dt.date.today().isoformat() / rel, here.read_bytes())
                done["kept_copy"].append(rel)
            _write(here, data)
            done["replaced"].append(rel)
    _remember(folder, files)
    _vault_script(folder, "vault_check").check_structure(folder, make=True)
    return done


def _inside(folder: Path, name: str) -> Path | None:
    return next((p for p in folder.resolve().parents if (p / name).exists()), None)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    do = ap.add_subparsers(dest="do", required=True)
    make = do.add_parser("new", help="make a vault")
    make.add_argument("folder", type=Path)
    make.add_argument("--name", default="", help="the owner's name")
    make.add_argument("--page", default="A4", help="A4 or Letter")
    make.add_argument("--spelling", default="British")
    do.add_parser("update", help="refresh a vault's scripts and rules").add_argument("folder", type=Path)
    do.add_parser("version", help="the version of this skill, or of a vault").add_argument("folder", type=Path, nargs="?")
    args = ap.parse_args(argv)
    try:
        if args.do == "version":
            print(version_of(args.folder))
        elif args.do == "update":
            old, done = version_of(args.folder), update(args.folder)
            print(f"{args.folder}: version {old} -> {version_of(args.folder)}. {len(done['replaced'])} files replaced, {len(done['added'])} added.")
            if done["kept_copy"]:
                print("Changed by hand, so a copy is kept in _system/replaced: " + ", ".join(done["kept_copy"]))
        else:
            written = new(args.folder, args.name, args.page, args.spelling)
            print(f"Made a CV vault in {args.folder}: {len(written)} files, version {version_of()}.")
            if outer := _inside(args.folder, ".obsidian"):
                print(f"Note: {outer} is an Obsidian vault too. Open {args.folder} in Obsidian as its own vault, or its links won't work.")
            if outer := _inside(args.folder, ".git"):
                print(f"Note: {outer} is a Git repository. A vault holds private records: never push it anywhere public.")
    except VaultError as error:
        print(f"STOPPED: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
