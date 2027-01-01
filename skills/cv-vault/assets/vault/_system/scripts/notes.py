#!/usr/bin/env python3
"""Read, write, validate and index the vault's notes.

    python3 _system/scripts/notes.py index                          rebuild index.md
    python3 _system/scripts/notes.py log <op> "<subject>" [line...]  append an entry to log.md

Fields and allowed values come from _system/schema.yaml. The owner's settings are in _system/settings.yaml.
From Python, write_note(path, fields, body) checks a note before it writes it.
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:
    raise SystemExit("This needs the Python package PyYAML. Install it with: python3 -m pip install pyyaml python-docx")

ROOT = Path(__file__).resolve().parents[2]
FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.S)
FULL_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PARTIAL_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")

INDEX_SECTIONS = [
    ("Profile", ["profile", "referees"]), ("Roles", ["role"]), ("Assignments", ["assignment"]),
    ("Qualifications", ["qualification"]), ("Achievements", ["achievement"]), ("Skills", ["skill"]),
    ("Work", ["work"]), ("Organisations", ["organisation"]), ("Role families", ["role-family"]),
    ("Sources", ["source"]), ("Applications", ["application"]),
]

DEFAULT_SETTINGS = {
    "name": "", "name-on-cv": "", "other-names": [], "page": "A4", "spelling": "British", "contact": ["email", "phone"],
    "cv": {"max-pages": 2, "sections": ["experience", "education", "skills"], "headings": [], "abbreviations": []},
    "letter": {"max-pages": 1},
    "expiry-days": 180, "profile-days": 60,
}


def console() -> None:
    """Print dashes and accents on any console, Windows included."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- settings and schema

def load_schema(root: Path = ROOT) -> dict:
    return yaml.safe_load((root / "_system" / "schema.yaml").read_text(encoding="utf-8"))


def load_settings(root: Path = ROOT) -> dict:
    """The owner's settings, with the default for everything left out or left empty."""
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    path = root / "_system" / "settings.yaml"
    own = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.is_file() else {}
    for key, value in own.items():
        if isinstance(settings.get(key), dict):
            settings[key].update({k: v for k, v in (value or {}).items() if v is not None})
        elif value is not None:
            settings[key] = value
    settings["name"] = str(settings["name"]).strip()
    settings["name-on-cv"] = str(settings["name-on-cv"]).strip() or settings["name"]
    return settings


# ---------------------------------------------------------------- reading and checking notes

def read_note(path: Path) -> tuple[dict, str]:
    """Return (fields, body). A note without front matter gives ({}, whole text)."""
    text = path.read_text(encoding="utf-8")
    m = FRONT.match(text)
    if not m:
        return {}, text
    fields = yaml.safe_load(m.group(1)) or {}
    if not isinstance(fields, dict):
        raise ValueError(f"{path.name}: front matter is not a set of fields")
    return {k: _plain(v) for k, v in fields.items()}, text[m.end():]


def _plain(value):
    """Dates parsed by YAML become ISO strings; lists are handled item by item."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()[:10]
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _empty(value) -> bool:
    return value is None or value == "" or value == []


def validate(fields: dict, schema: dict) -> list[str]:
    """Problems with one note's fields (without the file name)."""
    kind = fields.get("type")
    types = schema["types"]
    if kind not in types:
        return [f"unknown type {kind!r}"]
    required = list(types[kind]) if kind in schema["not_wiki"] else schema["wiki_common"] + types[kind]
    problems = [f"missing field {f}" for f in required if f not in fields]
    if kind not in schema["not_wiki"] and fields.get("status") not in schema["status"]:
        problems.append(f"status {fields.get('status')!r} is not one of {', '.join(schema['status'])}")
    for key, allowed in schema["enums"].items():
        t, field = key.split(".")
        if t != kind or _empty(fields.get(field)):
            continue
        values = fields[field] if isinstance(fields[field], list) else [fields[field]]
        bad = [v for v in values if v not in allowed and str(v) not in map(str, allowed)]
        if bad:
            problems.append(f"{field} {bad[0]!r} is not one of {', '.join(map(str, allowed))}")
    for field in schema["dates"]["full"]:
        v = fields.get(field)
        if not _empty(v) and not FULL_DATE.match(str(v)):
            problems.append(f"{field} {v!r} must be YYYY-MM-DD")
    for field in schema["dates"]["partial"]:
        v = fields.get(field)
        if not _empty(v) and not PARTIAL_DATE.match(str(v)):
            problems.append(f"{field} {v!r} must be YYYY, YYYY-MM or YYYY-MM-DD")
    if kind == "qualification" and not _empty(fields.get("awarded")) and not _empty(fields.get("expected")):
        problems.append("has both awarded and expected")
    if kind in schema["evidence_required"] and _empty(fields.get("evidence")):
        problems.append("evidence is empty")
    return problems


# ---------------------------------------------------------------- writing notes

def _ordered(fields: dict, schema: dict) -> dict:
    kind = fields.get("type")
    first = [] if kind in schema["not_wiki"] else list(schema["wiki_common"])
    order = first + list(schema["types"].get(kind, [])) + list(schema["wiki_optional"])
    out = {k: fields[k] for k in order if k in fields}
    out.update({k: v for k, v in fields.items() if k not in out})
    return out


def _dumpable(fields: dict, schema: dict) -> dict:
    """Full-date fields are written as dates; partial dates as text, so '2016' stays '2016'."""
    out = {}
    for k, v in fields.items():
        if k in schema["dates"]["full"] and isinstance(v, str) and FULL_DATE.match(v):
            v = dt.date.fromisoformat(v)
        elif k in schema["dates"]["partial"] and v is not None and not isinstance(v, str):
            v = str(v)
        out[k] = v
    return out


def write_note(path: Path, fields: dict, body: str, update: bool = False, root: Path = ROOT) -> None:
    """Validate and write a note. Unknown fields are kept; with update=True, so are fields the existing
    note has that `fields` leaves out. Refuses to overwrite a note when update=False."""
    path, schema = Path(path), load_schema(root)
    if path.exists():
        if not update:
            raise FileExistsError(f"{path.name} exists; pass update=True to change it")
        old, _ = read_note(path)
        fields = {**old, **fields}
    fields = {**fields, "updated": dt.date.today().isoformat()}
    problems = validate(fields, schema)
    if problems:
        raise ValueError(f"{path.name}: " + "; ".join(problems))
    front = yaml.safe_dump(_dumpable(_ordered(fields, schema), schema), sort_keys=False,
                           allow_unicode=True, width=10_000, default_flow_style=False)
    front = re.sub(r"(?m)^([^\s:#][^:\n]*): (?:null|'')$", r"\1:", front)   # empty, as Obsidian writes it
    if not body.startswith("\n"):
        body = "\n" + body
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{front}---\n{body}", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- what a CV was built from

BUILT = "_system/state/built.json"
OWN_TEXT = "(its own text)"
FILES = {".docx": "(its Word file)", ".pdf": "(its PDF file)"}


def fingerprint(path: Path) -> str:
    """A short code for what a file says. The dates of the last change and the last build don't count."""
    text = re.sub(r"(?m)^(?:updated|built):.*$", "", path.read_text(encoding="utf-8"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def used(fields: dict) -> list[str]:
    """The names of the notes that a CV, letter or text says it rests on."""
    links = fields.get("uses") or []
    found = [re.search(r"\[\[([^\]|#]+)", str(link)) for link in (links if isinstance(links, list) else [links])]
    return [Path(m.group(1).strip()).name.removesuffix(".md") if m else str(link) for m, link in zip(found, links)]


def built_from(root: Path = ROOT) -> dict:
    path = root / BUILT
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def remember_build(md: Path, root: Path = ROOT, made: tuple[str, ...] = ()) -> None:
    """Keep what each note said when this was built, so that a later change shows, even on the same day. Also keep
    which text its Word and PDF files come from: `made` has the endings of those made just now."""
    try:
        rel = Path(md).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:                          # a file outside the vault
        return
    names, state, own = set(used(read_note(md)[0])), built_from(root), fingerprint(Path(md))
    files = {key: own if ending in made else state.get(rel, {}).get(key) for ending, key in FILES.items()}
    state[rel] = {OWN_TEXT: own, **{key: code for key, code in files.items() if code},
                  **{p.stem: fingerprint(p) for p, _, _ in iter_notes(root) if p.stem in names}}
    (root / BUILT).parent.mkdir(parents=True, exist_ok=True)
    (root / BUILT).write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- index and log

def summary(body: str, limit: int = 120) -> str:
    """First sentence of the body, skipping headings, callouts, embeds and tables."""
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", ">", "!", "|", "---", "```")):
            continue
        s = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", s)
        s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
        s = re.sub(r"^[-*] ", "", s)
        m = re.match(r"(.+?[.!?])(\s|$)", s)
        s = m.group(1) if m else s
        return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"
    return ""


def iter_notes(root: Path = ROOT):
    """Yield (path, fields, body) for every note in wiki/ and every application note."""
    for base in ("wiki", "applications"):
        folder = root / base
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.md")):
            try:
                fields, body = read_note(path)
            except (ValueError, yaml.YAMLError):
                fields, body = {}, ""
            if base == "applications" and fields.get("type") != "application":
                continue
            yield path, fields, body


def rebuild_index(root: Path = ROOT) -> int:
    """Write index.md: one line per note, grouped by type. Returns the number of notes listed."""
    by_type: dict[str, list[str]] = {}
    count = 0
    for path, fields, body in iter_notes(root):
        line = f"- [[{path.stem}]]"
        text = summary(body)
        if text:
            line += f" — {text}"
        by_type.setdefault(fields.get("type", "unknown"), []).append(line)
        count += 1
    parts = ["# Index", "", "One line per note, by type. Rebuilt by `notes.py index`; don't edit by hand.", ""]
    for title, kinds in INDEX_SECTIONS:
        parts += [f"## {title}", ""]
        lines = sorted(l for k in kinds for l in by_type.get(k, []))
        parts += lines + ([""] if lines else [])
    outputs = sorted(p for p in (root / "outputs").rglob("*") if p.is_file()) if (root / "outputs").is_dir() else []
    parts += ["## Outputs", ""] + [f"- [[{p.relative_to(root).as_posix()}|{p.name}]]" for p in outputs]
    (root / "index.md").write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8", newline="\n")
    return count


def append_log(root: Path, op: str, subject: str, lines: list[str]) -> None:
    entry = f"\n## [{dt.date.today().isoformat()}] {op} | {subject}\n" + "".join(f"- {l}\n" for l in lines)
    with (root / "log.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write(entry)


def main(argv: list[str]) -> int:
    console()
    if argv[:1] == ["index"]:
        print(f"index: {rebuild_index(ROOT)} notes")
        return 0
    if argv[:1] == ["log"] and len(argv) >= 3:
        append_log(ROOT, argv[1], argv[2], argv[3:])
        print(f"log: {argv[1]} | {argv[2]}")
        return 0
    print(__doc__)
    return 0 if argv[:1] in (["-h"], ["--help"]) else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
