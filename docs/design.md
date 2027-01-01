# cv-vault: design

Written 1 January 2027. Travis Carlson chose option A and approved this design the same day.

## Why

Most people keep their career in a pile of old CVs, a folder of certificates and their own memory. Every application starts by digging through the pile, and the facts drift: a date changes between two CVs, a course is listed that nobody can find the certificate for, and a sentence written by an AI ends up in a CV as if it were true.

Travis built a vault that stops this for his own career: one folder of plain-text notes, each fact written once with its evidence, and everything else built from it. This repository is that way of working, made into a skill that other people can install and use for their own careers. Many of them are not programmers, so installing it and the first run have to be simple.

## Goals

1. One thing to install, and one sentence to start: "set up my CV vault".
2. The same routines as the vault it came from: add documents, apply, profile a company, write CVs and letters, look for jobs, practise an interview, check everything.
3. Every line in a CV or letter can be traced to a note, and every note to its evidence.
4. Works for any career. Names, page size, spelling, kinds of job and search words are settings, not code.
5. A fix made here reaches people who already have a vault, without touching what they wrote.

## Not goals

- Submitting applications or sending messages. Claude prepares, the owner sends.
- Designed CVs with graphics. One clean layout that application software can read.
- CVs in languages other than English, in this version.
- A rebuilt Excel workbook. The original has one because its owner started from a spreadsheet. The Obsidian views do that job here.

## It has failed if

- a CV holds a line its owner could not defend in an interview;
- anything from Travis's own records turns up in this repository;
- someone's private papers are read, listed or copied without their yes;
- an update overwrites something a person wrote.

## Limits

- Claude needs a folder on the owner's computer: the Claude desktop app, Claude Code, or another agent that can read and write files there.
- The scripts need Python 3.10 or later with PyYAML and python-docx. Word files also need pandoc, and PDF files need LibreOffice and poppler too. Scanned papers need tesseract. Where one is missing, the rest still works.
- When Claude works on a linked computer, its shell there sees the vault's folder and nothing else. So the scripts and rules are copied into the vault, and the vault records which version it has.
- A skill uploaded to the Claude app may hold one `SKILL.md`, a name of at most 64 characters and a description of at most 1,024.

## Ways considered

| | Shape | For | Against | |
|---|---|---|---|---|
| A | One skill with everything in it | One thing to install and update | Someone who wants only the cover letter rules gets the rest too | **Chosen** |
| B | Separate skills for the vault, CVs and letters, company profiles, job scan and interviews | People take only what they want | All need the same vault and scripts, so there is more to keep in step | |
| C | An empty copy of the vault, with no skill | Closest to the original | Fixes never reach copies already made, and a copy made through GitHub could publish someone's records by mistake | |

## How it is put together

```text
cv-vault/                      the repository, which is also a Claude Code plugin and marketplace
├─ .claude-plugin/             plugin.json and marketplace.json
├─ skills/cv-vault/            the skill: this folder alone is what the Claude app takes
│  ├─ SKILL.md                 finds the vault, picks the routine, holds the rules that always apply
│  ├─ references/              one file per routine, read when it is needed
│  ├─ scripts/make_vault.py    makes a new vault and updates an old one
│  └─ assets/vault/            the empty vault: notes, views, templates, settings and scripts
├─ examples/                   a made-up person's papers, to try it on
├─ tests/                      the tests
└─ docs/                       this design and the build plan
```

**Setting up.** Claude asks for a few basics: where the vault should live, the name on the CV, contact details, page size and spelling, the kinds of job wanted, anything that must never be written down, and where old papers are kept. It makes the vault, lists the career documents it finds, and copies in only what the owner approves. Files whose names mark them as pay, tax, medical or identity papers are never opened.

**Evidence.** Each note carries its evidence and a status. Evidence has a rank from 1 (an official record) to 5 (text that was generated, or that nobody has confirmed). Rank decides conflicts, and the losing claim stays visible on the note. Only notes that are verified, confirmed by the owner, or in the owner's own past documents may be used in a CV. A qualification not yet awarded is listed as expected.

**Building.** CVs and letters are written as plain text, then built into Word and PDF. A check reads the finished files back the way application software does, and says what it would miss.

**Updating.** The scripts and rules inside a vault belong to the skill and are replaced by an update. Notes, settings, templates, views and the owner's own rules (`_system/my-rules.md`) are never replaced. A skill file the owner has changed is kept as a copy before it is replaced.

## Made general

| In the original | Here |
|---|---|
| Names, dates and rulings written into the rules and scripts | `settings.yaml` for facts, `my-rules.md` for rulings |
| A4 only | A4 or Letter |
| A fixed list of abbreviations from one trade | Any short form that is never explained is reported. Common ones, and ones the owner lists, are left alone |
| Deployments | Assignments: a posting, mission, deployment or client project inside a role |
| Document search written around one person's folders | Works on any folder the owner names, and matches the owner's name from the settings |
| Employers and search words for the job scan | Empty, filled in with the owner |
| The CV workbook | Left out |

## Privacy

- Nothing is copied from the original vault by folder. Rules are rewritten, and scripts are carried over one at a time with personal details taken out.
- Tests and examples use a made-up person, made-up employers, `example.com` addresses and phone numbers reserved for fiction.
- Before every upload to GitHub, a check searches every file and every commit for the names, employers, email addresses and phone numbers in the original vault. That check and its word list are kept out of this repository.
- The scripts send nothing anywhere. Only the job scan goes online, and it only reads public job lists.

## Testing

1. The unit tests, on a copy of the vault made fresh for each test.
2. The whole first run, from the made-up person's papers to an approved copy, without an AI.
3. A fresh Claude that has not seen the original sets up a vault for the made-up person from an empty folder, applies for a made-up job, and reports where the instructions let it down.
4. The same in Google Antigravity, installed from GitHub.
5. The repository's own rules: versions agree, links work, and the skill keeps to the upload limits.

## Changed while building

- The Claude app can add the repository by name, so most people need no file. The file stays as a second way in. It lies in the repository itself, and a test keeps it equal to the source, so an update needs no release.
- A new check compares each note's status with the rank of its evidence.
- The checks remember what the notes said when a CV was built. In the first version they compared dates, and missed a change made on the same day.
- The trial by a fresh Claude gave 27 points. The main ones: a letter was checked as if it were a CV, contact details were written down twice, and nothing said what to do when a required skill is missing. All are dealt with in 1.0.0.
- Google Antigravity then did the same job on Windows, without pandoc, LibreOffice and tesseract, and gave 14 points. The main ones: a CV that had no Word file yet was hardly checked, and a scan that nobody could read was listed as "not about your career". All are dealt with in 1.0.0.
- In that trial the letter moved praise for Robin's records onto the training of volunteers, and the writer's own last look missed it. Fresh sessions found it every time, with the old rule as well as with a sharper one. So holding each line against its notes is now a job of its own, for a fresh helper where the app has one.
- The tests also run on Windows and macOS with the programs installed by the commands the skill gives. On Windows that showed two faults: a terminal that was open before couldn't find pandoc, and Git for Windows brings one of poppler's three programs, so poppler looked complete when it wasn't. The scripts now ask Windows for its current list of program folders.

## Who decided what

- **Travis:** option A, and this design. The repository stays private until he has looked through it.
- **Claude's calls, open to change:** the name `cv-vault`, the MIT licence, the made-up person, "assignment" for deployment, flat `raw/` folders, and the word lists the document search uses.
