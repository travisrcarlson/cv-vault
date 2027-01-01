# Documents

Every paper goes the same way: copied into `raw/`, read, and turned into notes. The original stays where it was.

## Search folders

```
python3 _system/scripts/inventory.py "<folder>" ["<folder>" ...]
```

It copies nothing. It writes a numbered list, `_system/ingest/Ingest list <date>.md`, with a `.csv` beside it. Papers whose names say pay, tax, bank, medical or identity are never opened, only counted. If the folder isn't connected yet, ask for access to read it, and say why.

Show the owner the list in a few lines: how many of each kind, every file under "Not sure" and "Could not be read", and what was left out and why. One that could not be read may be a scan of a certificate, so ask the owner what it is. Name the contracts and offer letters, because they state pay, and so will the copies in `raw/`. Then ask which numbers to leave out, and which "Not sure" files are theirs. Copy only after their yes, in the words they used:

```
python3 _system/scripts/copy_sources.py list "_system/ingest/Ingest list 2027-01-02.csv" --approved-by "Robin, 2 January 2027" --leave-out 3,7 --also 12
```

If a paper they expected is missing from the list, `--private-names` shows what was held back by its name. They can still have it filed by hand.

## File one paper

For a file they give you, or one they dropped in `raw/inbox`:

```
python3 _system/scripts/copy_sources.py file "<file>" certificates
```

The folders are `certificates`, `records` (contracts, offer letters, service records), `letters` (references), `cvs`, `cover-letters`, `forms` and `own-notes` (self-assessments, career notes). The same content is never filed twice: the script says where it already is.

Pay slips, tax, bank, medical and identity papers don't belong in the vault, and neither do other people's papers. If one turns up, say so and leave it where it is. The same goes for a contract the owner would rather keep out: read it where it is, take the facts below, and let the note rest on their word.

## Read it into the notes

1. **Read it:** `python3 _system/scripts/extract_text.py "raw/certificates/<file>"`. If it is a scan, compare names and dates with a picture of the page, because character recognition misreads digits.
2. **Is it the owner's?** Look for their name. If it is someone else's, use nothing from it and tell the owner.
3. **Write what it proves** into every note it touches, new or existing, by the rules in [evidence](evidence.md).

   | Paper | Take | Leave out |
   |---|---|---|
   | Certificate, diploma, transcript | the exact title, the issuer, the date, hours or level, the expiry date | numbers that identify the person |
   | Confirmation of enrolment | the programme, and when it is expected to end | any hint that it is finished |
   | Contract, offer letter | job title, organisation, start date, full-time or part-time | pay, bank details, home address, identity numbers |
   | Reference | who wrote it, in what position, what they say the owner did | their contact details. Ask the owner whether the writer has agreed to be a referee. Only then do the details go in `Referees.md`, which stays `to-confirm` while nobody is on it |
   | CV, cover letter, form | each role, date, duty and number, as a claim of rank 4 | pay history, date of birth |

4. **Compare it with what is there.** A difference becomes a Conflict or a To confirm. A paper that answers a To find removes it.

Certificates can go in batches. Finish each CV and each contract, with its conflicts, before you start on the next, and take the newest CV first. Read side by side, small differences between them get lost.

It is done when `python3 _system/scripts/vault_check.py raw cited notes evidence privacy` finds nothing: every paper is listed and linked from a note, and every note's status fits its evidence. Then finish as `CLAUDE.md` says, and put the points the owner must confirm at the top of your answer.

## Look for missing papers

1. Collect every `to_find` in `wiki/`.
2. Ask where to look: folders, email, cloud storage. Use only what they name, and search by issuer and title instead of reading through.
3. List what you found and where. Papers they approve go to `raw/inbox`, then through the steps above.
4. For the rest, say how to get a copy: most issuers and former employers will send one on request. Offer to draft the message, which the owner sends.
