# CVs and letters

A CV or letter is written as a plain text file (`.md`). The script turns it into Word and PDF. Change the text file and build again; don't edit the Word file, because the next build replaces it.

## Where it goes

- **A standing CV** for each role family, in `outputs/`. The role family's note says which: `standing-cv: outputs/CV - Water quality.md`.
- **A CV or letter for one job**, in that application's folder, such as `Robin Ashdown - CV.md`. The employer sees the file name.

## Write a CV

Read the role family's note first. Then pick the notes that matter for this job and may be used (see [evidence](evidence.md)). This layout is what the software employers use to sort applications (ATS) can read, and the check expects it:

```
---
type: cv
uses:
  - "[[Profile]]"
  - "[[Calderbrook Water - Water Quality Scientist]]"
  - "[[University of Eastmere - MSc Hydrology]]"
  - "[[Eastmere First Aid - First Aid at Work]]"
---
# Robin Ashdown

Eastmere, United Kingdom | +44 7700 900123 | robin.ashdown@example.com

## Professional Summary

Environmental scientist with ten years in river and drinking water quality, from sampling in the field to running a monitoring programme.

## Skills

- **Monitoring:** sampling plans, chain of custody, telemetry data
- **Reporting:** trend analysis in R, monthly reports to the regulator

## Professional Experience

### Water Quality Scientist

Calderbrook Water, Eastmere | March 2019 – present

- Run the sampling programme for 46 sites and report the results to the regulator each month.

## Education

- **MSc Hydrology**, University of Eastmere, expected September 2027

## Certifications and Training

- First Aid at Work, Eastmere First Aid, March 2024
```

- **`uses`** lists every note the text rests on. The checks use it to say when a CV has gone stale or holds something it may not.
- **Each job** has its title as a `###` heading, and under it one line: `Employer, place | Month YYYY – Month YYYY`, or `present`. Latest job first.
- **Bullets** start with what the owner did and end with what came of it. Numbers only where the evidence has them. Two to five for recent jobs, fewer for old ones.
- **Abbreviations** are written out once with the short form in brackets, unless everyone in that line of work knows them. Those go in `abbreviations` in the settings.
- **The advert's own words**, where a note supports them. Recruiters search for those words. Never add one the owner has no evidence for: tell them which are missing.
- **Headings** are plain ones. Use `headings` in the settings for others that are normal in the owner's line of work.
- **A certificate that runs out soon** is listed with its end date. Tell the owner, so that they can renew it.
- **Leave out** a photo, date of birth, marital status, and "references available on request", unless the employer asks.

## Write a letter

Same front matter, with `type: letter`. The name is the `#` heading, as on the CV. Under it the contact line, the date, the employer's name and place, a line in bold with the exact job title and reference, the greeting, the text, and the name. No other headings, and no tables or pictures.

- One page, about 250 to 400 words.
- **Open** with the job's main duty and the owner's nearest experience with it. Skip "I am writing to apply".
- **Then** evidence for the two or three things the advert asks for most, each with a real example from the notes.
- **Why them:** one specific thing from the [company profile](company-profiles.md), tied to the owner's own work.
- **Something they require and the owner lacks:** suggest one honest sentence, with what the owner has done that comes nearest and how they would learn the rest. The owner decides whether it goes in.
- **Close** in a sentence or two.
- Let facts do the praising. "I ran the programme for 46 sites" says more than "I am a highly skilled leader", and nobody can argue with it.
- Write as the owner would speak. If their earlier letters are in `raw/cover-letters`, take the tone from those.

## Answer a question on a form

Put the answers in one file, `Form answers.md`:

```
---
type: text
uses:
  - "[[Calderbrook Water - Water Quality Scientist]]"
  - "[[Sample turnaround cut from nine days to four]]"
---
# Form answers

## Tell us about a time when you improved how something was done. (At most 100 words)

In 2022 I cut the time from taking a sample to having its result from nine days to four. I changed the courier's route and the order of the tests in the laboratory. I know the numbers from the laboratory's own dates, before and after the change.

*47 words.*
```

Count characters or words as the form does, and stay under the limit. Answer the question that is asked, in the first sentence. Then give the example. If the nearest story in the notes doesn't quite answer it, tell the owner and ask for a better one. Don't bend the story.

## Build and check

```
python3 _system/scripts/build_doc.py "<file.md>"
python3 _system/scripts/vault_check.py outputs ats privacy
```

- Build CVs, letters and texts alike, and again after every change. A `type: text` gets no Word or PDF file, only its date, which the checks need.
- If pandoc or LibreOffice is missing, the build still checks and dates the text, and says which file it couldn't make. Tell the owner, with the line that installs the program. Nobody has counted the pages then.
- `vault_check.py ats` checks every CV that hasn't been sent. For one file by itself: `python3 _system/scripts/ats_check.py "<cv.md>"`.
- The build stops when the text is over the limit. Then cut words: the oldest jobs first, then bullets that say the same twice. Smaller type makes it harder to read, and the limit is there for the reader. A role family or a file can have its own `max-pages`.
- Look at the finished pages as a picture before you hand them over: page breaks, lone lines, an address that runs over.
- Tell the owner which words from the advert are missing from the CV and letter, and why.

## Hold every line against its notes

Do this last, as a job of its own. Whoever wrote a line reads past its mistakes: in a trial, the writer found every line in order, and each fresh reader found the same three that weren't. So if your app can start a fresh helper, such as a subagent, give it the text and the notes in `uses`, and ask it for every line that fails. If it can't, open each note again, and don't go from memory.

A line stays only if all three answers are yes:

1. Does a note say this, and about the same thing? Where two facts share a sentence, praise for one easily slides onto the other.
2. Does the note say as much as the line does? Closing phrases such as "across all sites" often have no source.
3. Could the owner explain it in an interview?

This goes for what a letter says about the employer too.

Correct what fails, most often by cutting words. Don't make a line exact by hanging dates and brackets on it: the notes hold those, and a letter has to read well. Then build again, and tell the owner what you changed.
