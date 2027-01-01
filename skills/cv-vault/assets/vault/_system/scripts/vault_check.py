#!/usr/bin/env python3
"""Checks for the vault that need no judgement.

    python3 _system/scripts/vault_check.py lint               run every check
    python3 _system/scripts/vault_check.py <check> [<check>]  run some
    python3 _system/scripts/vault_check.py structure --make   make any missing folders

Each check prints "<check> OK", or one problem per line. Exits 1 if there is something to fix. What `expiry` and
`files` find is for the owner to know, so it doesn't count.
Checks: structure, settings, raw, notes, evidence, privacy, bases, index, cited, expiry, duplicates, copies, outputs, files, ats, profiles.
"""
from __future__ import annotations

import csv
import hashlib
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import notes  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"\[\[([^\]|#]+)")

REQUIRED_DIRS = [
    "raw/inbox", "raw/records", "raw/letters", "raw/certificates", "raw/cvs", "raw/cover-letters",
    "raw/forms", "raw/own-notes",
    "wiki/roles", "wiki/assignments", "wiki/qualifications", "wiki/achievements", "wiki/skills",
    "wiki/work", "wiki/organisations", "wiki/role-families", "wiki/sources",
    "applications", "outputs", "views",
    "_system/templates", "_system/scripts", "_system/rules", "_system/scan", "_system/ingest", "_system/state",
]
REQUIRED_FILES = ["CLAUDE.md", "AGENTS.md", "Dashboard.md", "index.md", "log.md", "wiki/Profile.md", "wiki/Referees.md",
                  "_system/cv-vault.yaml", "_system/settings.yaml", "_system/schema.yaml"]


# ---------------------------------------------------------------- the folder itself

def check_structure(root: Path = ROOT, make: bool = False) -> list[str]:
    if make:
        for d in REQUIRED_DIRS:
            (root / d).mkdir(parents=True, exist_ok=True)
    problems = [f"missing folder: {d}" for d in REQUIRED_DIRS if not (root / d).is_dir()]
    problems += [f"missing file: {f}" for f in REQUIRED_FILES if not (root / f).is_file()]
    return problems


CONTACT_KINDS = ("email", "phone", "linkedin", "website")


def check_settings(root: Path = ROOT) -> list[str]:
    """The settings every script relies on are filled in with values they know."""
    s = notes.load_settings(root)
    problems = [] if s["name"] else ["_system/settings.yaml: name is empty"]
    if str(s["page"]).lower() not in ("a4", "letter"):
        problems.append(f"_system/settings.yaml: page is {s['page']!r}, not A4 or Letter")
    odd = [c for c in s["contact"] if str(c).lower() not in CONTACT_KINDS]
    if odd:
        problems.append(f"_system/settings.yaml: contact {odd[0]!r} is not one of {', '.join(CONTACT_KINDS)}")
    return problems


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_raw(root: Path = ROOT) -> list[str]:
    """Every file in raw/ (except raw/inbox) is in the manifest and unchanged; every manifest row exists."""
    raw = root / "raw"
    manifest = raw / "manifest.csv"
    listed: dict[str, str] = {}
    if manifest.exists():
        with manifest.open(newline="", encoding="utf-8") as f:
            listed = {row["raw_path"]: row["sha256"] for row in csv.DictReader(f)}
    problems = []
    for rel, digest in sorted(listed.items()):
        path = root / rel
        if not path.is_file():
            problems.append(f"missing: {rel}")
        elif _sha256(path) != digest:
            problems.append(f"changed: {rel}")
    if raw.is_dir():
        for path in sorted(raw.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and path != manifest and not rel.startswith("raw/inbox/") and not path.name.startswith(".") and rel not in listed:
                problems.append(f"unlisted: {rel}")
    return problems


ONEDRIVE = re.compile(r"[A-Za-z0-9-]{2,}")
OTHER_CONFLICTS = re.compile(r"conflicted copy|\.sync-conflict-", re.I)          # Dropbox and Nextcloud, Syncthing


def check_conflict_copies(root: Path = ROOT) -> list[str]:
    """Second copies a sync service made when a file changed in two places. raw/ keeps its files' own names."""
    problems = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if rel.parts[0] in (".obsidian", "raw") or not path.is_file():
            continue
        twin = any(ONEDRIVE.fullmatch(path.stem[m.end():]) and path.with_name(path.stem[:m.start()] + path.suffix).exists()
                   for m in re.finditer("-", path.stem))
        if twin or OTHER_CONFLICTS.search(path.name):
            problems.append(f"sync conflict copy: {rel.as_posix()}")
    return problems


# ---------------------------------------------------------------- the notes

def check_notes(root: Path = ROOT) -> list[str]:
    """Every wiki note and application note has valid fields (see _system/schema.yaml)."""
    schema = notes.load_schema(root)
    problems = []
    for path, fields, _ in notes.iter_notes(root):
        rel = path.relative_to(root).as_posix()
        if not fields:
            problems.append(f"{rel}: no readable front matter")
            continue
        problems += [f"{rel}: {p}" for p in notes.validate(fields, schema)]
    return problems


RAW_RANK = {"certificates": 1, "records": 1, "letters": 2, "cvs": 4, "cover-letters": 4, "forms": 4, "own-notes": 4}
STATUS_RANK = {"verified": 2, "confirmed": 3, "own-record": 4}          # the weakest rank that still supports the status
SHOWS_A_SKILL = ("role", "assignment", "qualification", "achievement", "work")


def _evidence_rank(target: str, root: Path, byname: dict[str, dict], skill: bool = False) -> int | None:
    """The rank of what an evidence link points to, or None when it points to nothing that can be evidence."""
    target = target.strip()
    parts = target.split("/")
    note = byname.get(parts[-1].removesuffix(".md"))
    if note is None:
        if len(parts) == 1:                             # Obsidian may write the file name alone
            found = [p for p in (root / "raw").rglob(target) if p.is_file()] if re.search(r"\.\w+$", target) else []
            parts = found[0].relative_to(root).parts if len(found) == 1 else ("",)
        return RAW_RANK.get(parts[1]) if len(parts) > 2 and parts[0] == "raw" and root.joinpath(*parts).is_file() else None
    if note.get("type") == "source":
        if note.get("rank"):
            return int(note["rank"])
        file = LINK.search(str(note.get("file") or ""))
        return _evidence_rank(file.group(1), root, {}) if file else None
    return STATUS_RANK.get(note.get("status"), 5) if skill and note.get("type") in SHOWS_A_SKILL else None


def check_evidence(root: Path = ROOT) -> list[str]:
    """Every evidence link leads to a paper in raw/ or a source note (for a skill, also to the note that shows it),
    and the best of them is good enough for the note's status."""
    byname = {path.stem: fields for path, fields, _ in notes.iter_notes(root)}
    problems = []
    for path, fields, _ in notes.iter_notes(root):
        if fields.get("type") in (None, "application", "source", "organisation", "role-family"):
            continue
        links = fields.get("evidence") or []
        ranks = []
        for item in links if isinstance(links, list) else [links]:
            link = LINK.search(str(item))
            rank = _evidence_rank(link.group(1), root, byname, fields["type"] == "skill") if link else None
            if rank is None:
                problems.append(f"{path.stem}: this evidence leads nowhere: {item}")
            else:
                ranks.append(rank)
        allowed = STATUS_RANK.get(fields.get("status"))
        if allowed and ranks and min(ranks) > allowed:
            problems.append(f"{path.stem}: {fields['status']}, but its best evidence has rank {min(ranks)}")
        elif allowed and not links:
            problems.append(f"{path.stem}: {fields['status']}, but it names no evidence")
    return problems


def check_index(root: Path = ROOT) -> list[str]:
    """Every wiki note and application note is listed in index.md."""
    index = root / "index.md"
    text = index.read_text(encoding="utf-8") if index.exists() else ""
    return [f"not in index.md: {path.relative_to(root).as_posix()}"
            for path, _, _ in notes.iter_notes(root) if f"[[{path.stem}]]" not in text]


CITED_FOLDERS = ("raw/records", "raw/certificates", "raw/letters")


def check_cited(root: Path = ROOT, folders: tuple[str, ...] = CITED_FOLDERS) -> list[str]:
    """Every raw file in `folders` is linked from at least one note."""
    linked: set[str] = set()
    for base in ("wiki", "applications"):
        for path in (root / base).rglob("*.md") if (root / base).is_dir() else []:
            for target in LINK.findall(path.read_text(encoding="utf-8")):
                linked.add(target.strip())
                linked.add(Path(target.strip()).name)
    problems = []
    for folder in folders:
        for path in sorted((root / folder).rglob("*")) if (root / folder).is_dir() else []:
            rel = path.relative_to(root).as_posix()
            if path.is_file() and not path.name.startswith(".") and rel not in linked and path.name not in linked:
                problems.append(f"not cited by any note: {rel}")
    return problems


def _qualifications(root: Path):
    for path, fields, _ in notes.iter_notes(root):
        if fields.get("type") == "qualification" and fields.get("status") != "superseded":
            yield path, fields


def check_expiry(root: Path = ROOT, days: int | None = None) -> list[str]:
    """Qualifications that have run out, or will within `days` (expiry-days in the settings), and courses that
    should have been finished by now."""
    days = days if days is not None else int(notes.load_settings(root)["expiry-days"])
    today = date.today()
    found = []
    for path, fields in _qualifications(root):
        due = str(fields.get("expected") or "")
        if due and not fields.get("awarded") and due < today.isoformat()[:len(due)]:
            found.append((due, f"expected {due}, and that has passed. Was it awarded? {path.stem}"))
        value = str(fields.get("expires") or "")
        if not notes.FULL_DATE.match(value):
            continue
        expires = date.fromisoformat(value)
        if expires < today:
            found.append((value, f"expired {value}: {path.stem}"))
        elif expires <= today + timedelta(days=days):
            found.append((value, f"expires {value}: {path.stem}"))
    return [text for _, text in sorted(found)]


def check_duplicates(root: Path = ROOT) -> list[str]:
    """Two qualification notes with the same issuer and title, or two credentials resting on one certificate file."""
    titles, files = defaultdict(list), defaultdict(list)
    for path, fields in _qualifications(root):
        issuer = str(fields.get("issuer") or "").strip("[]")
        title = path.stem.split(" - ", 1)[-1]
        titles[issuer.lower(), re.sub(r"[\W_]+", " ", title.lower()).strip()].append(path.stem)
        for target in {t.strip() for item in fields.get("evidence") or [] for t in LINK.findall(str(item))}:
            if target.startswith("raw/certificates/"):
                files[target].append(path.stem)
    problems = [f"same issuer and title: {' | '.join(sorted(names))}" for names in titles.values() if len(names) > 1]
    problems += [f"one certificate, {len(names)} credentials: {target}: {' | '.join(sorted(names))}"
                 for target, names in files.items() if len(names) > 1]
    return sorted(problems)


OPEN_STAGES = ("watching", "drafting", "submitted", "interview", "offer")


def check_profiles(root: Path = ROOT, days: int | None = None) -> list[str]:
    """Every open application links its organisation, and that note has a company profile checked in the last
    `days` (profile-days in the settings)."""
    days = days if days is not None else int(notes.load_settings(root)["profile-days"])
    found = []
    for path, fields, _ in notes.iter_notes(root):
        if fields.get("type") != "application" or fields.get("stage") not in OPEN_STAGES:
            continue
        organisation = str(fields.get("organisation") or "")
        link = LINK.search(organisation)
        note = root / "wiki" / "organisations" / f"{link.group(1).strip()}.md" if link else None
        if note is None or not note.is_file():
            found.append(f"{path.stem}: organisation is not linked to a company note: {organisation or 'none'}")
            continue
        org, body = notes.read_note(note)
        checked = str(org.get("profile-checked") or "")
        if "## Company profile" not in body or not notes.FULL_DATE.match(checked):
            found.append(f"{path.stem}: no company profile yet: {note.stem}")
        elif (age := (date.today() - date.fromisoformat(checked)).days) > days:
            found.append(f"{path.stem}: company profile is {age} days old: {note.stem}")
    return found


def check_bases(root: Path = ROOT) -> list[str]:
    """Every .base in views/ parses, and every property its views order, group or sort by is a
    schema field, a file.* property, or a formula the file defines."""
    yaml = notes.yaml
    schema = notes.load_schema(root)
    known = set(schema["wiki_common"]) | set(schema["wiki_optional"])
    for fields in schema["types"].values():
        known |= set(fields)
    problems = []
    for path in sorted((root / "views").glob("*.base")) if (root / "views").is_dir() else []:
        rel = path.relative_to(root).as_posix()
        try:
            base = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            problems.append(f"{rel}: YAML error: {str(e).splitlines()[0]}")
            continue
        formulas = set((base.get("formulas") or {}).keys())
        for view in base.get("views") or []:
            named = list(view.get("order") or [])
            if view.get("groupBy"):
                named.append(view["groupBy"].get("property", ""))
            named += [s.get("property", "") for s in view.get("sort") or []]
            for prop in map(str, named):
                if prop.startswith("file."):
                    continue
                if prop.startswith("formula."):
                    if prop[len("formula."):] not in formulas:
                        problems.append(f"{rel}: view {view.get('name')}: undefined formula {prop}")
                elif prop.removeprefix("note.") not in known:
                    problems.append(f"{rel}: view {view.get('name')}: unknown property {prop}")
    return problems


# ---------------------------------------------------------------- privacy

PRIVACY = [
    ("pay", re.compile(r"(?i)\b(salary|salaries|wages?|remuneration|stipend|pay(?:slip|sheet|stub)?|pay (?:rate|scale))\b[^\n]{0,30}?\d")),
    ("identity number", re.compile(r"(?i)\b(passport|identity card|id (?:card|number|no\.?)|social (?:security|insurance)|national insurance"
                                   r"|driv(?:ing|er'?s) licen[cs]e|tax (?:id|number|reference)|ssn|sin|bsn|nino|service (?:no\.?|number))\b"
                                   r"[^\n]{0,25}?\b(?!(?:19|20)\d\d(?:-\d\d-\d\d|[ -](?:19|20)\d\d)\b)[A-Z]{0,3} ?\d(?:[ -]?\d){4,}")),        # not a date or a run of years
    ("identity number", re.compile(r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])")),                                     # US social security
    ("identity number", re.compile(r"\b(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z] ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b")),   # UK national insurance
    ("bank account", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")),                  # IBAN
    ("date of birth", re.compile(r"(?i)\b(date of birth|birth ?da(?:y|te)|d\.o\.b\.?|dob)\b[^\n]{0,15}?\d|\bborn\b[^\n]{0,15}?\b\d{1,2}[ /.-]")),
]
CODES = "AED|AUD|CAD|CHF|DKK|EUR|GBP|INR|JPY|NOK|NZD|PLN|SEK|SGD|USD|ZAR"
CURRENCY = re.compile(rf"(?i)(?:\b(?:{CODES})\s?|[€$£¥₹]\s?)\d[\d,.]*|\b\d[\d,.]*\s?(?:{CODES})\b|\d[\d,.]*\s?[€£]")
NOT_PAY = re.compile(r"(?i)\b(budgets?|values?|valued|worth|revenue|income|sales|sold|sell|profits?|loss(?:es)?|sav(?:e|ed|ing|ings)|costs?|costing"
                     r"|fund(?:s|ing|ed|raising)?|rais(?:e|ed|ing)|grants?|donations?|bids?|tenders?|turnover|portfolio|procurement|purchas\w*|spen[dt]\w*"
                     r"|invest\w*|assets?|stock|inventory|prizes?|claims?|debts?|loans?|deals?|contracts?|orders?|projects?|programmes?|programs?"
                     r"|cut|reduc\w*|fines?|fees?|equipment)\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"""(?<![\w/.+-])(?:
      \+\d{1,3}(?:[\s.-]?\(?\d{1,4}\)?){2,5}              # +44 7700 900123, +1 (555) 010-0199
    | \(\d{2,5}\)[\s.-]?\d{3,4}[\s.-]?\d{3,4}             # (555) 010-0199
    | \d{3}[.-]\d{3}[.-]\d{4}                             # 555-010-0199
    | 0\d{1,4}[\s-]?\d{3,4}[\s-]?\d{3,4}                  # 07700 900123, 020 7946 0123, 06-12345678
    )(?![\w/-]|\.\d)""", re.X)
NOT_PHONE = re.compile(r"(?i)\b(certificate|licen[cs]e|registration|reference|ref|serial|order|isbn|issn|doi)\b")
SAYS_PHONE = re.compile(r"(?i)\b(phone|tel|telephone|mobile|cell|call|whatsapp)\b")
CONTACT_OK = {"wiki/Profile.md", "wiki/Referees.md"}


def _private_terms(root: Path) -> list[str]:
    path = root / "_system" / "private-terms.txt"
    if not path.exists():
        return []
    return [t.strip() for t in path.read_text(encoding="utf-8").splitlines() if t.strip() and not t.startswith("#")]


def _phones(line: str) -> list[str]:
    found = [m.group(0) for m in PHONE.finditer(line)]
    if NOT_PHONE.search(line) and not SAYS_PHONE.search(line):
        found = [p for p in found if p.startswith("+")]
    return found


def check_privacy(root: Path = ROOT) -> list[str]:
    """Pay, identity numbers, dates of birth, contact details outside Profile and Referees, and private
    terms, in the notes, applications and outputs. raw/ and saved adverts are not checked. A private term
    is reported by its number in the list, so the term itself is never printed."""
    terms = [(i, re.compile(rf"(?i)(?<!\w){re.escape(t)}(?!\w)")) for i, t in enumerate(_private_terms(root), 1)]
    profile = root / "wiki" / "Profile.md"
    own = profile.read_text(encoding="utf-8").lower() if profile.exists() else ""
    own_digits = [re.sub(r"\D", "", x) for x in re.findall(r"\+?\(?\d[\d ()./-]{6,}\d", own)]
    problems = []
    files = [p for base in ("wiki", "applications", "outputs") if (root / base).is_dir()
             for p in sorted((root / base).rglob("*.md")) if p.name != "Advert.md"]
    for path in files:
        rel = path.relative_to(root).as_posix()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            found = [kind for kind, rx in PRIVACY if rx.search(line)]
            if CURRENCY.search(line) and not NOT_PAY.search(line):
                found.append("pay")
            if rel not in CONTACT_OK:
                mails, phones = EMAIL.findall(line), _phones(line)
                if not rel.startswith("wiki/"):          # a CV or letter carries the owner's own details, as in Profile.md
                    mails = [m for m in mails if m.lower() not in own]
                    phones = [x for x in phones if not any(d.endswith(re.sub(r"\D", "", x)[-8:]) for d in own_digits)]
                found += ["email"] * bool(mails) + ["phone"] * bool(phones)
            found += [f"private term #{i}" for i, rx in terms if rx.search(line)]
            for kind in dict.fromkeys(found):
                problems.append(f"{rel}:{n}: {kind}")
    return problems


# ---------------------------------------------------------------- CVs, letters and other outputs

OUTPUT_TYPES = ("cv", "letter", "text")
NOT_DONE = re.compile(r"(?i)\b(expect(?:ed|s|ing)?|in progress|due|studying|enrolled|ongoing|completing|to be (?:awarded|completed))\b")
SHORT = {"doctor of philosophy": "phd", "master of business administration": "mba", "master of science": "msc", "master of arts": "ma",
         "master of engineering": "meng", "master of laws": "llm", "bachelor of science": "bsc", "bachelor of arts": "ba",
         "bachelor of engineering": "beng", "bachelor of laws": "llb"}


def _outputs(root: Path, kinds=OUTPUT_TYPES):
    """CVs, letters and other texts in outputs/ and in applications not yet sent. A file named as a CV counts
    even without front matter, so that it can't slip past the checks."""
    for base in ("outputs", "applications"):
        for path in sorted((root / base).rglob("*.md")) if (root / base).is_dir() else []:
            if base == "applications" and _sent(path.parent):
                continue
            kind = notes.read_note(path)[0].get("type")
            if kind in kinds or (kind is None and "cv" in kinds and re.search(r"\b(CV|R[ée]sum[ée])\b", path.stem)):
                yield path


def _sent(folder: Path) -> bool:
    """Whether this folder's application has gone in: its files are then frozen."""
    note = folder / f"{folder.name}.md"
    return note.is_file() and notes.read_note(note)[0].get("stage") not in ("watching", "drafting", None, "")


def _plain(text: str) -> str:
    """Small letters, no dots, signs or 'in', so that 'M.Sc. in Hydrology' and 'MSc Hydrology' read the same."""
    return re.sub(r"\s+", " ", re.sub(r"\b(in|of)\b", " ", re.sub(r"[^\w\s]", "", text.lower()))).strip()


def _ways(name: str, fields: dict) -> list[str]:
    """How a CV may name this qualification: its title, the title with the degree shortened, and `cv-names`."""
    title = name.split(" - ", 1)[-1].lower()
    ways = [title] + [title.replace(long, short) for long, short in SHORT.items() if long in title]
    names = fields.get("cv-names") or []
    return [_plain(w) for w in ways + [str(n) for n in (names if isinstance(names, list) else [names])]]


def check_outputs(root: Path = ROOT) -> list[str]:
    """CVs, letters and texts are built from notes that may be used, and are not older than them.
    A qualification not yet awarded must be shown as expected, in progress or due. One that isn't built yet is
    checked as well."""
    byname = {path.stem: (path, fields) for path, fields, _ in notes.iter_notes(root)}
    problems, built_from = [], notes.built_from(root)
    for path in _outputs(root):
        rel = path.relative_to(root).as_posix()
        fields, body = notes.read_note(path)
        built, uses, then = str(fields.get("built") or ""), notes.used(fields), built_from.get(rel, {})
        dated = bool(notes.FULL_DATE.match(built))
        if not fields.get("type") or not uses:
            problems.append(f"{rel}: needs type and uses (the notes it rests on) in its front matter")
        elif not dated:
            problems.append(f"{rel}: not built yet: run build_doc.py on it")
        if dated and then and then[notes.OWN_TEXT] != notes.fingerprint(path):
            problems.append(f"{rel}: its text changed after it was built")
        if re.search(r"(?i)references?\s+(?:are\s+)?available", body):
            problems.append(f"{rel}: takes a line to say references are available: leave it out")
        for name in uses:
            if name not in byname:
                problems.append(f"{rel}: no such note: {name}")
                continue
            source, note = byname[name]
            if note.get("status") in ("to-confirm", "superseded"):
                problems.append(f"{rel}: uses a {note['status']} note: {name}")
            if dated and (then[name] != notes.fingerprint(source) if name in then else str(note.get("updated") or "") > built):
                problems.append(f"{rel}: {name} changed after this was built")
            if note.get("type") == "qualification" and note.get("expected") and not note.get("awarded"):
                lines = [l for l in body.splitlines() if any(f" {w} " in f" {_plain(l)} " for w in _ways(name, note))]
                if not lines:
                    problems.append(f"{rel}: {name} is not awarded yet, and the line that names it was not found: "
                                    "add the wording used here to cv-names on its note")
                problems += [f"{rel}: not awarded yet, so say \"expected\": {l.strip()[:90]}" for l in lines if not NOT_DONE.search(l)]
    return problems


def check_files(root: Path = ROOT) -> list[str]:
    """CVs and letters whose Word or PDF file is missing, or was made from an older text. Happens where a program is
    missing, or on a second computer."""
    problems, built_from = [], notes.built_from(root)
    for path in _outputs(root, ("cv", "letter")):
        rel, own = path.relative_to(root).as_posix(), notes.fingerprint(path)
        then = built_from.get(rel, {})
        if not notes.FULL_DATE.match(str(notes.read_note(path)[0].get("built") or "")) or then.get(notes.OWN_TEXT, own) != own:
            continue                                                    # `outputs` says that it has to be built
        kinds = ((".docx", "Word"), (".pdf", "PDF"))
        if missing := [kind for ending, kind in kinds if not path.with_suffix(ending).is_file()]:
            problems.append(f"{rel}: no {' or '.join(missing)} file yet")
        problems += [f"{rel}: the {kind} file is older than the text, so don't send it" for ending, kind in kinds
                     if kind not in missing and then.get(notes.FILES[ending], own) != own]
    return problems


def check_ats(root: Path = ROOT) -> list[str]:
    """Can application software read each CV that has not been sent? The rules are in ats_check.py."""
    import ats_check
    settings = notes.load_settings(root)
    return [f"{path.relative_to(root).as_posix()}: {problem}" for path in _outputs(root, ("cv",))
            for problem in ats_check.check(path, settings)]


CHECKS = {"structure": check_structure, "settings": check_settings, "raw": check_raw, "notes": check_notes,
          "evidence": check_evidence, "privacy": check_privacy, "bases": check_bases, "index": check_index, "cited": check_cited,
          "expiry": check_expiry, "duplicates": check_duplicates, "copies": check_conflict_copies,
          "outputs": check_outputs, "files": check_files, "ats": check_ats, "profiles": check_profiles}
FOR_THE_OWNER = ("expiry", "files")         # not mistakes, but something to tell the owner


def main(argv: list[str]) -> int:
    notes.console()
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    make = "--make" in argv
    names = [a for a in argv if a != "--make"]
    unknown = [n for n in names if n not in CHECKS and n != "lint"]
    if unknown or not names:
        print(__doc__ if not unknown else f"no such check: {', '.join(unknown)}. Checks: {', '.join(CHECKS)}, lint")
        return 2
    failed = False
    for name in list(CHECKS) if "lint" in names else names:
        problems = check_structure(ROOT, make) if name == "structure" else CHECKS[name](ROOT)
        if problems:
            failed = failed or name not in FOR_THE_OWNER
            print(f"{name}:" + (" (tell the owner)" if name in FOR_THE_OWNER else ""))
            print("\n".join(f"  {p}" for p in problems))
        else:
            print(f"{name} OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
