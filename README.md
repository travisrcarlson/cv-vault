# CV vault

**Your whole career in one folder, every fact linked to its source, and every CV, cover letter and interview answer built from it.**

CV vault is a skill for Claude and other AI agents. You give it your pile of old CVs and certificates. It turns them into plain notes, one for each job, course and result, and links each fact to the paper it comes from. From then on it writes your applications from those notes, and nothing else.

Why bother? Because an AI that writes your CV from memory makes things up, and you are the one in the interview. Here, a line gets into your CV only when one of your papers backs it or you have confirmed it.

<img src="docs/images/sample-cv.png" alt="A one-page CV for the made-up Robin Ashdown, built by the skill" width="460">

## What you can say to it

| Say | What happens |
|---|---|
| "Set up my CV vault" | It asks a few questions, makes the folder, finds your old papers, and copies in only the ones you approve |
| "I want to apply for this", with the advert | It compares the advert with your notes, tells you honestly where you fit and where you don't, and writes the CV, the letter and the answers for the form |
| "What should I know about this employer?" | A profile with sources: what they do, what they look for, the news, and good questions to ask them |
| "Look for jobs" | It reads the public job lists of employers you choose, and shows what is new |
| "Interview me for this job" | It practises with you, one question at a time, with true stories from your notes |
| "I have a new certificate" | It files the certificate and updates every note it touches |
| "Check everything" | It finds dates that disagree, certificates about to run out, and CVs that are out of date |

It never sends an application, signs in anywhere or writes to an employer. You do that.

## Install it

**In the Claude app** (claude.ai or the desktop app, on a computer):

1. Open **Plugins** in the sidebar. In some versions it is under **Customize**.
2. Choose **Add**, then **Add marketplace**, and type `travisrcarlson/cv-vault`.
3. Add **cv-vault** from the list. Turn on **Sync automatically** if you want fixes to arrive by themselves.

If you don't see *Add marketplace*, download `cv-vault.skill` from the [latest release](https://github.com/travisrcarlson/cv-vault/releases/latest) and choose **Add**, then **Upload plugin**. On a personal plan, *Code execution and file creation* has to be on, under Settings, Capabilities.

**In Claude Code**, in a terminal:

```
claude plugin marketplace add travisrcarlson/cv-vault
claude plugin install cv-vault@cv-vault
```

**In Google Antigravity, Codex, Cursor and others**, in a terminal, with [Node.js](https://nodejs.org) installed:

```
npx skills add travisrcarlson/cv-vault
```

## Start

Your vault is a folder on your own computer, so Claude needs a folder it can work in. In the Claude desktop app, start a chat, press **+**, choose **Add folder** and pick a new, empty folder. In the other apps, open that folder. Then say:

> Set up my CV vault.

Start small. One recent CV and your main certificates are enough for a first good CV. To see how it goes before you use your own papers, [try it on Robin Ashdown](examples/robin-ashdown/README.md), who is made up.

The notes are plain text. [Obsidian](https://obsidian.md), which is free, shows them best, with a dashboard of your applications, your certificates and what is still to confirm. Any text editor opens them too.

## How it works

```mermaid
flowchart LR
  P["Your papers: CVs, certificates, letters"] -- "copied, never changed" --> R["raw/"]
  R -- "read, ranked and compared" --> N["Notes: one for each job, course and result"]
  Y["What you confirm"] --> N
  N -- "only what a paper backs or you confirm" --> D["CV, letter, form answers"]
  A["A job advert"] --> D
  D --> C["Checks"]
  C -- "you read it, you send it" --> E["Employer"]
```

Not every paper proves the same. A certificate counts for more than your own old CV, and a sentence that an AI wrote counts for nothing until you confirm it. When two papers disagree, the better one wins, and the note keeps both, so you can see what was decided and why.

Every CV is also read back the way employers' software does it. The check says if a heading, a date or a layout would get lost.

## Your privacy

- The vault stays in the folder you choose. The skill has no server and no account, and collects nothing.
- The AI you use does read your papers and notes to do its work. So they go to the company behind it, such as Anthropic for Claude, under the terms of your account with it.
- Files whose names say pay, tax, bank, medical or identity are never opened when it searches your folders.
- Pay, identity numbers and dates of birth stay out of the notes. So does any word you put on your own private list. A contract does state your pay, so you choose whether it is copied.
- Only the job scan goes on the internet by itself, and it only reads public job lists. When you ask for a company profile, your AI looks that company up on the web.
- Don't put your vault on GitHub or anywhere else that other people can read.

## Good to know

- **You need** Python 3.10 or later with two packages, `pyyaml` and `python-docx`. Word and PDF files also need [pandoc](https://pandoc.org/installing.html), [LibreOffice](https://www.libreoffice.org/download) and poppler, and scanned papers need tesseract. In the Claude desktop app these are normally there already. Elsewhere the skill tells you what is missing and how to get it.
- **CVs are in English** for now, on A4 or Letter paper, in British, American, Canadian or another spelling.
- **One layout.** It is plain on purpose, because software has to read it. There are no designs to choose from.
- **The job scan** reads 17 kinds of job site. Sites change, so one of them will stop working now and then. [Tell me](https://github.com/travisrcarlson/cv-vault/issues) when it does.
- **It can be wrong.** Read every line before you send it. You have to be able to explain it.

## Updates

With *Sync automatically* on, the skill updates itself. Otherwise choose **Check for updates** in the Claude app, run `claude plugin marketplace update cv-vault` and then `claude plugin update cv-vault@cv-vault` in Claude Code, or install it again elsewhere. Then tell it "update the vault", because your vault has its own copy of the scripts and rules. Your notes, settings and own rules are never touched.

## Something wrong?

[Open an issue](https://github.com/travisrcarlson/cv-vault/issues) and say what you asked, what happened and which app you use. Leave out names, employers and papers: issues are public.

## Where it comes from

I built this way of working for my own career first, with Claude, and then made it into something other people can use. None of my own records are in here.

- Keeping plain notes that an AI maintains comes from Andrej Karpathy's [LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
- The ideas of scanning employers' job lists and of keeping a bank of interview stories come from santifer's [career-ops](https://github.com/santifer/career-ops). None of its code is in here.
- What the CV check looks for starts from Greenhouse's list of [reasons a CV can't be read](https://support.greenhouse.io/hc/en-us/articles/200989175-Unsuccessful-resume-parse).

## For developers

`skills/cv-vault` is the skill, and the repository is also a Claude Code plugin and marketplace. The [design](docs/design.md) says why it is the way it is.

```
python3 -m pip install -r requirements-dev.txt
python3 -m unittest discover -s tests
claude plugin validate .
```

Tests and examples use made-up people and employers. Please keep it that way in pull requests.

[MIT licence](LICENSE)
