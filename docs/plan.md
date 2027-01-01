# cv-vault implementation plan

> **For agentic workers:** work through this plan task by task (superpowers:executing-plans or superpowers:subagent-driven-development). Steps use checkboxes for tracking.

**Goal:** a skill, installable from GitHub, that sets up and runs a CV vault for anyone.

**Architecture:** the repository is a Claude Code plugin and its own marketplace. The skill folder holds the instructions, a script that makes and updates vaults, and the empty vault with its own scripts and rules, so a vault works wherever its folder is open. Scripts are carried over from the original vault one at a time, tests first, with personal details replaced by settings.

**Tech stack:** Markdown, Python 3.10+ (PyYAML, python-docx), pandoc, LibreOffice, poppler, tesseract, unittest, GitHub Actions.

**Spec:** [design.md](design.md)

## Global constraints

- No name, employer, address, date or ruling from the original vault in any file or commit.
- The made-up person is Robin Ashdown, an environmental scientist. Addresses end in `example.com` or `.example`; phone numbers come from ranges reserved for fiction (`+44 7700 900xxx`).
- `SKILL.md`: under 500 lines; `name` is `cv-vault`; `description` at most 1,024 characters; `compatibility` at most 500; only `name`, `description`, `license`, `compatibility` and `metadata` in the front matter.
- Scripts: standard library plus PyYAML and python-docx. Every file is read and written as UTF-8. Nothing is deleted. Messages say what to do next, in plain words.
- The version is the same in `SKILL.md`, `plugin.json` and `assets/vault/_system/cv-vault.yaml`.
- Instructions call the person "the owner" and never assume he or she.

## Review focus

1. `make_vault.py new` pointed at a folder that already has files: it writes nothing over them and says so. → Task 1
2. Names with accents, hyphens, apostrophes or a single word: the CV check, the document search and the file details all accept them. → Tasks 4 and 5
3. A downloads folder with thousands of files: the search opens at most 200 files whose names say nothing, and says how many it left unopened. → Task 4
4. pandoc, LibreOffice or poppler missing: one line naming the missing tool, not a traceback. → Task 5
5. Output with dashes or accents on a Windows console that isn't UTF-8: no crash. → Task 2

Each task ends with its tests passing and a commit.

---

### Task 1: The empty vault and the script that makes it

**Files:** create `skills/cv-vault/scripts/make_vault.py`, `skills/cv-vault/assets/vault/**` (root notes, `_system/settings.yaml`, `cv-vault.yaml`, `my-rules.md`, `private-terms.txt`), `tests/helpers.py`, `tests/test_make_vault.py`

**Produces:** `new(folder: Path, name="", page="A4", spelling="British") -> list[str]`, raising `VaultError`; `update(folder: Path) -> dict[str, list[str]]` with keys `replaced`, `added`, `kept_copy`; `version_of(folder: Path) -> str`. Command line: `make_vault.py new <folder> [--name --page --spelling]`, `update <folder>`, `version [<folder>]`. `tests/helpers.py` gives `make_vault_for_test(case, **settings) -> Path`.

- [x] Tests: a new vault has every folder and file the structure check wants; the rules from `references/` are inside it; the name and page size land in `settings.yaml`; a folder that is already a vault is refused; a folder holding a file with the same name as a starter file is refused and nothing is written; an update replaces a script, keeps notes, settings, views, templates and `my-rules.md`, adds a missing starter file, and keeps a copy of a script the owner changed.
- [x] Write the script and the starter files. Managed files (scripts, `_system/rules/`, `schema.yaml`, `CLAUDE.md`, `AGENTS.md`) have their SHA-256 recorded in `_system/state/managed.json`.

### Task 2: Notes and settings

**Files:** create `assets/vault/_system/scripts/notes.py`, `_system/schema.yaml`, `_system/templates/*.md`; `tests/test_notes.py`, `tests/test_index.py`

**Produces:** `load_schema(root)`, `load_settings(root) -> dict` with every default filled in, `read_note(path) -> (fields, body)`, `validate(fields, schema) -> list[str]`, `write_note(path, fields, body, update=False, root=ROOT)`, `iter_notes(root)`, `rebuild_index(root) -> int`, `append_log(root, op, subject, lines)`, `console()` (UTF-8 output). Command line: `index`, `log`.

- [x] Tests carried over, with `assignment` in place of deployment; plus settings: missing file gives the defaults, a partial file is merged, `name-on-cv` falls back to `name`.

### Task 3: The checks and the views

**Files:** create `_system/scripts/vault_check.py`, `views/*.base`; `tests/test_structure.py`, `test_bases.py`, `test_lint.py`, `test_outputs.py`, `test_privacy.py`, `test_profiles.py`

**Produces:** `check_<name>(root) -> list[str]` for structure, settings, raw, notes, privacy, bases, index, cited, expiry, duplicates, conflicts, outputs, ats, profiles. `structure --make` creates missing folders.

- [x] Tests carried over. New: identity numbers from several countries; phone numbers in several national styles, and dates or year ranges that must not be taken for one; a qualification not yet awarded must say "expected" or "in progress" in a CV; conflict copies from OneDrive, Dropbox and Syncthing.

### Task 4: Documents

**Files:** create `_system/scripts/extract_text.py`, `inventory.py`, `copy_sources.py`; `tests/test_extract.py`, `test_inventory.py`, `test_copy.py`

**Produces:** `extract_text.extract(path, pages=None) -> str`; `inventory.scan(sources, names, pinned=None, reader=first_text, read_limit=200) -> Found(items, left_out, private, others)`, `inventory.write_list(found, folder) -> (md, csv)`; `copy_sources.copy_approved(list_csv, root, approved_by, leave_out=()) -> int`, `copy_sources.file_one(path, folder, root) -> str`.

- [x] Tests: papers named as pay, tax, medical or identity are never opened and only counted; a certificate that doesn't name the owner is listed as unsure; identical files collapse; the same name with other content gets ` - 2`; nothing is copied without an approval; a second run copies nothing; `file_one` moves from the inbox and refuses a file already in `raw/`.

### Task 5: CVs and letters

**Files:** create `_system/scripts/build_doc.py`, `ats_check.py`, `_system/templates/CV reference.docx`, `tools/make_reference.py`; `tests/test_build_doc.py`, `test_ats_check.py`

**Produces:** `build(md, max_pages=None, ats=True) -> BuildResult(docx, pdf, pages, size, tables)`, raising `BuildError`; `ats_check.check(md, settings=None) -> list[str]`, `check_markdown(text, settings) -> list[str]`.

- [x] Tests carried over. New: Letter size from the settings; `built` is stamped on a CV; a missing tool gives one line; names with accents and apostrophes; a short form that is never explained is reported unless it is common or listed in the settings.

### Task 6: The job scan

**Files:** create `_system/scripts/scan_jobs.py`, `_system/scan/employers.csv`, `_system/scan/settings.yaml`; `tests/test_scan_jobs.py`

**Produces:** the 17 readers, `scan(root, web, today, only, workers)`, and the `drop` command, as in the original. An empty employer list gives one line saying how to fill it in.

- [x] Tests carried over with made-up employers and trades.

### Task 7: The instructions

**Files:** create `skills/cv-vault/SKILL.md` and `references/` (setup, evidence, documents, applications, company-profiles, cvs-and-letters, job-scan, interviews, checks); `tests/test_repository.py`

- [x] Tests: front matter limits; every link between files resolves; every script and option named in the instructions exists; the version is the same everywhere.

### Task 8: The made-up person

**Files:** create `tools/make_examples.py`, `examples/robin-ashdown/**`; `tests/test_first_run.py`

- [x] Test: new vault → document search → approval → copy → notes → index → every check passes, with the payslip and passport files never opened.

### Task 9: Packaging

**Files:** create `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `README.md`, `LICENSE`, `CHANGELOG.md`, `.github/workflows/tests.yml`, `tools/package_skill.py`

- [x] `claude plugin validate .` passes; installing from the local folder works; `npx skills add . --list` finds the skill; the `.skill` file holds one folder with one `SKILL.md`.

### Task 10: Trial by a fresh Claude

- [x] A Claude that has seen neither the original vault nor this conversation sets up a vault for Robin from an empty folder, applies for the made-up job and builds the CV and letter. Every place where the instructions failed it is fixed, with a test where a test can hold it.

### Task 11: GitHub

- [x] The check for private details passes on every file and commit.
- [x] Private repository made, pushed, tests run there, release with the `.skill` file.
- [x] Google Antigravity installs it from GitHub and repeats the first run. Every place where the instructions failed it is fixed too.
