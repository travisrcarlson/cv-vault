# Checks, questions and updates

## Check everything

```
python3 _system/scripts/vault_check.py lint
```

It runs every check that needs no judgement, and prints `OK` or one problem on each line. To run some of them, name them: `vault_check.py notes privacy`. Lines under `expiry` and `files` are for the owner to know, and don't count as a failure.

| Check | What it finds | What to do |
|---|---|---|
| `structure`, `settings` | a missing folder or file, a setting that isn't filled in | `structure --make` makes missing folders |
| `raw` | a paper in `raw/` that was added by hand, changed or lost | file it with `copy_sources.py`, or ask the owner what happened |
| `notes` | a field that is missing or has a value it may not have | correct the note |
| `evidence` | a link to proof that isn't there, or a status its evidence doesn't support | correct the link, or lower the status |
| `privacy` | pay, identity numbers, a date of birth, contact details, a private term | take it out of the note. A private term is named only by its number in the list |
| `bases`, `index` | a view that names an unknown field, a note missing from the index | correct the view, or run `notes.py index` |
| `cited` | an official paper that no note uses | read it into the notes: [documents](documents.md) |
| `expiry` | certificates that have run out or soon will, and courses that should be finished by now | tell the owner, soonest first. For a course, ask whether it was awarded |
| `duplicates` | the same qualification twice, or two resting on one certificate | ask which is right |
| `copies` | second copies of a file, left by a sync service | compare them, and ask before anything goes |
| `outputs` | a CV, letter or text whose notes changed after it was built, whose own text did, that uses a note it may not, or that shows an unfinished qualification as finished | correct and rebuild: [CVs and letters](cvs-and-letters.md) |
| `files` | a CV or letter with no Word or PDF file yet, or with one that was made from an older text | build it again. If a program is missing, tell the owner which one, and not to send the old file |
| `ats` | what application software would misread in a CV | the line says how |
| `profiles` | an open application without a fresh company profile | [company profiles](company-profiles.md) |

Then look for what a script can't see:

- two notes that contradict each other;
- CVs and texts that say something else than their notes, or something grander. Hold every line of each standing CV against its notes, as the end of [CVs and letters](cvs-and-letters.md) describes;
- facts in applications already sent that have changed since: see "A fact turns out to be wrong" in [applications](applications.md);
- confirmed facts that would help and that no CV uses;
- jobs that overlap or leave a gap the owner should be ready to explain;
- open points the owner could settle in a minute.

Report the findings, the ones that need a decision first. Correct slips in form yourself. Anything that changes a fact waits for the owner's yes.

## Answer a question

Answer from the notes and name the note, so that the owner can check. If the notes don't say, tell them that, and where the answer might be. An answer that took some work and will be needed again goes back into the vault, as an achievement or on a skill note.

## Rebuild the standing CVs

`vault_check.py outputs` lists the stale ones. Bring the text in line with its notes, build it, and check it: [CVs and letters](cvs-and-letters.md). Files of applications that were sent stay as they are.

## Update the vault

The scripts and rules in `_system/` come from the cv-vault skill. `_system/cv-vault.yaml` says which version the vault has. To bring them up to date, run this from a newer copy of the skill:

```
python3 "<the skill's folder>/scripts/make_vault.py" update "<the vault's folder>"
```

If the shell on the owner's computer can't see the skill, clone it there first, outside the vault: `git clone --depth 1 https://github.com/travisrcarlson/cv-vault "$HOME/cv-vault"`.

An update replaces only the skill's own files. Notes, settings, views, templates and `_system/my-rules.md` are never touched. A script or rule the owner has changed is first copied to `_system/replaced/`: tell them, and move a changed rule to `_system/my-rules.md`, where it lasts. Afterwards run `vault_check.py lint`, because a newer version may check more.
