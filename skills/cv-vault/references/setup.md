# Setting up a vault

A small start is fine. One recent CV and the main certificates give a vault that can already build a CV, and the rest can follow on any day. The owner can stop after each step, and the vault stays usable.

## 1. Ask

Ask these together, with a suggestion for each, and accept "you choose" as an answer:

1. **Where should the vault live?** Suggest a new folder called `CV Vault` in their Documents. It has to be new or empty. A folder that syncs (OneDrive, iCloud, Dropbox) is fine, and gives them a backup.
2. **What name goes on the CV?** Also any other name on older papers, such as a name before marriage.
3. **Which contact details may a CV show?** Email, phone, town and country, and a LinkedIn or website address if they use one.
4. **What work are they looking for?** One to three kinds of job. Each becomes a role family with its own CV.
5. **Is there anything that must never be written down?** For example a project name under a confidentiality agreement.
6. **Where are the old papers?** A folder of certificates, Documents, Downloads.

Take the page size and the spelling from their country, and say what you chose: Letter for the United States and Canada, A4 elsewhere.

One vault holds one person. For two people, make two vaults in two folders.

## 2. Make the vault

```
python3 "<this skill's folder>/scripts/make_vault.py" new "<folder>" --name "Robin Ashdown" --page A4 --spelling British
```

On Windows it is `python` or `py` instead of `python3`, here and everywhere below. The shell has to see both this skill and the new folder:

- **Claude Code, Antigravity, Codex, Cursor:** it does, so run the command.
- **The Claude app, with a folder connected on the owner's computer:** the shell there sees only the connected folders. Bring the skill to it first: `git clone --depth 1 https://github.com/travisrcarlson/cv-vault "$HOME/cv-vault"`, then run `"$HOME/cv-vault/skills/cv-vault/scripts/make_vault.py"` in that shell. If GitHub can't be reached from there, make the vault in your own workspace and copy its files into the connected folder with the same paths, at most 50 in one call. Then run `python3 _system/scripts/vault_check.py structure --make` in it, which makes the empty folders.

Everything after this runs from the vault's folder, with the vault's own scripts. See what the computer has:

```
python3 _system/scripts/programs.py
```

It names each missing program, what that stops, and how to get it. Installing programs on the owner's computer is their decision: show them the line and ask. Without them everything else still works. Without pandoc, CVs and letters are written and checked as text, and the Word and PDF files wait. Without LibreOffice there is a Word file and no PDF. Without tesseract, scanned papers wait.

## 3. Write down what they told you

- `_system/settings.yaml`: the names, and under `contact` which of `email`, `phone`, `linkedin` and `website` every CV has to show. Town and country go on every CV anyway, so they aren't listed there.
- `wiki/Profile.md`: the contact details, with `status: confirmed` and `evidence: ["[[Confirmations]]"]`. They stand there and nowhere else.
- `wiki/sources/Confirmations.md`: one entry, dated today, with the other facts they gave. For the contact details, write that the ones on [[Profile]] are confirmed.
- `_system/private-terms.txt`: the words they never want written, one on each line. Write them nowhere else.
- `wiki/role-families/`: one note for each kind of job, from its template. For now, what that kind of employer values and the words its adverts use.

## 4. Bring in the papers

Follow [documents](documents.md): search the folders they named, show the list, copy what they approve, and read it into notes. Nothing is copied before they say yes.

When there are many papers, read the newest CV and the certificates first. The newest CV gives the roles, and the certificates and contracts then prove or correct them.

## 5. Build the first CV

Follow [CVs and letters](cvs-and-letters.md) for the role family they want first. It shows them what the vault is for, and it brings out what is still missing.

## 6. Finish

1. Run `python3 _system/scripts/vault_check.py lint`, and fix what it finds. It is done when it finds nothing but lines under `expiry` and `files`, which are for the owner to know. Things to confirm may stay open: they are on the notes, and the dashboard lists them.
2. Log it: `python3 _system/scripts/notes.py log setup "First papers and CV" "<what is in it>"`.
3. Tell the owner where the vault is, what it holds, and what is still to confirm or to find, most useful first.
4. Say how to look at it: in Obsidian, a free app, choose "Open folder as vault" and open `Dashboard`. Without Obsidian the notes are plain text files that any editor opens.
5. Give them three things to say next time: "I want to apply for this job" with the advert, "add this certificate", and "check everything".
