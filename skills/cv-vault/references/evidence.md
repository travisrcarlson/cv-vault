# Evidence and notes

## How much a source proves

The rank comes from the folder a paper is filed in.

| Rank | What it is | Where |
|---|---|---|
| 1 | An official record: certificate, diploma, transcript, contract, offer letter, service record | `raw/certificates`, `raw/records` |
| 2 | A letter by someone else, such as a reference | `raw/letters` |
| 3 | The owner's word, given to you and dated | `wiki/sources/Confirmations.md` |
| 4 | The owner's own older papers: CVs, cover letters, forms, self-assessments | `raw/cvs`, `raw/cover-letters`, `raw/forms`, `raw/own-notes` |
| 5 | Text nobody stands behind: written by an AI, or from a source nobody knows | a source note with `rank: 5` |

A CV that an AI wrote or polished looks like rank 4 and is rank 5 until the owner has been through it line by line. Ask about it when its claims are grander than the other papers. If an AI wrote only a part, such as the summary, leave that part out and use the rest as rank 4.

## Status

| `status` | Backed by | In a CV, letter or form? |
|---|---|---|
| `verified` | rank 1 or 2 | yes |
| `confirmed` | rank 3 | yes |
| `own-record` | rank 4 only | yes |
| `to-confirm` | rank 5, or a disagreement that rank can't settle | not until the owner confirms it |
| `superseded` | the owner no longer lists it | never |

The status covers a note's main facts. For a role those are the title, the employer and the dates, so an offer letter makes it `verified`. It does not prove the duties and numbers in the text: each of those ends with its own source, and counts for as much as that source does. In the same way, a skill that only an old CV mentions is `own-record`, also when the job it was used in is `verified`.

On organisation, role-family and source notes the ranks don't apply. They are `confirmed`, and `to-confirm` only while the owner has something to settle there.

`vault_check.py evidence` compares each note's status with its links.

## When two sources disagree

The higher rank wins. The losing claim stays on the same note, with both sources and both values:

```
> [!warning] Conflict
> Start date. *CV 2021.docx* says February 2019, *Offer letter.pdf* says March 2019. Used: March 2019 (rank 1).
```

When the ranks are equal, set `status: to-confirm` and ask the owner. A date corrected without a trace is how two CVs came to disagree in the first place.

Two numbers that were each right in their own year are no conflict. Write both with their years: "40 sites in 2021, 46 since 2023". A CV takes the one that is true now.

## Open points

An open point stands on the note it is about. The views collect them, so there is no other list to keep.

```
> [!question] To confirm
> Was the team 6 people or 8? The 2021 CV says 6, the 2023 CV says 8.

> [!question] To find
> The certificate for this course.
```

- *To confirm* goes with `status: to-confirm` when the whole note depends on it. When it is about one detail, keep the status, and leave that detail out of CVs.
- *To find* is for a role, qualification or piece of work that should have an official paper and doesn't. Put the same words in the field `to_find`. Remove both when the paper comes in.

A driving licence and a right to work are proved by identity papers, which stay out of the vault. They stand on `Profile.md` on the owner's word, with nothing to find.

## What the owner tells you

Add it to `Confirmations.md` the same day, then link `[[Confirmations]]` from each note it supports:

```
### 2 January 2027
- The sampling programme has had 46 sites since 2022. (The 2021 CV says 40, which was right then.)

### 9 January 2027
- Corrects 2 January: 46 sites since 2023, not 2022. The list of sites shows it.
```

Entries are added, never changed. After a correction, change every note that rests on the old one. "I think so" confirms nothing: keep the point open.

For each number or result that may stand in a CV, also one from an old CV, ask once how they know it, because that is what an interviewer will ask. If they can't say, write the line without the number.

## Notes

One note for each thing an employer could ask about. Copy the template for its type from `_system/templates/`. The fields and their allowed values are in `_system/schema.yaml`.

| `type` | One note for |
|---|---|
| `role` | each job, paid or not |
| `assignment` | a posting, mission, placement or client project inside a role |
| `qualification` | each credential an employer could check. The modules of a programme are listed inside its note |
| `achievement` | one result: the situation, what the owner did, what came of it, and ready CV lines |
| `skill` | one skill that adverts in the owner's field ask for, with links to the notes that show it |
| `work` | a publication, report, tool, talk or design |
| `organisation` | an employer, an issuer, or a company applied to. Holds the company profile |
| `role-family` | one kind of job the owner goes for |
| `source` | a paper that proves several facts, or one whose rank differs from its folder's. `file` links the paper |

- **Names** say what the thing is, without dates or facts that may change: `Calderbrook Water - Water Quality Scientist`. A qualification is `Issuer - Title`, or the title alone while the issuer isn't known. Use letters, digits, spaces and `. _ -`, because other signs break links.
- **Evidence** is a list of links in quotes: `evidence: ["[[raw/certificates/First Aid at Work.pdf]]"]`. Link a file in `raw/`, a source note or `[[Confirmations]]`. Only a skill may link other notes, the ones that show it.
- **Claims in the text** each end with their source, when a note rests on more than one.
- **Dates** hold what the source shows and no more: `2019`, `2019-03` or `2019-03-04`. Never guess a day. `expires`, `deadline`, `follow-up`, `applied`, `found`, `updated` and `profile-checked` are always whole dates.
- **Not finished yet:** fill in `expected` and leave `awarded` empty.

For a batch of notes, let the script write them. It refuses a note with a wrong field and sets `updated`:

```python
import sys; sys.path.insert(0, "_system/scripts"); sys.dont_write_bytecode = True
from pathlib import Path
import notes
notes.write_note(Path("wiki/qualifications/Eastmere First Aid - First Aid at Work.md"),
    {"type": "qualification", "status": "verified", "evidence": ["[[raw/certificates/First Aid at Work.pdf]]"],
     "kind": "certificate", "issuer": "[[Eastmere First Aid]]", "awarded": "2024-03-15", "expected": None,
     "expires": "2027-03-14", "hours": None},
    "A three-day course in first aid at work.\n")       # update=True changes a note that is there already
```
