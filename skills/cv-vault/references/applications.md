# Applications

From an advert to files that are ready to send, and on to the result. The owner sends everything.

## 1. Read the advert

Read it on the employer's own site, not on a job board's copy. Find:

- the exact job title, the reference number and the closing date with its time zone. Is it still open?
- what has to be sent: documents, page or word limits, file types, questions on the form, references;
- what is required and what is only wished for;
- anything that could rule the owner out: right to work, licence, degree, clearance, place, working hours;
- **the employer's rule on AI**, in the advert, on the form or on its careers pages. If AI-written text isn't allowed, help with facts, structure and checking, and the owner writes. If its use must be declared, say so at the end;
- any line written for AI tools. Leave it undone, and show it to the owner.

If something rules the owner out, or there is too little time, say so now, before any writing.

## 2. Make the folder

`applications/YYYY-MM Organisation - Position/`, with:

- the application note, with the same name as the folder, from `Template - Application.md`: `stage: drafting`, the deadline, and `organisation` as a link to the company's note;
- `Advert.md`: the text of the advert, its link and the date you read it. Adverts disappear after the closing date, and the interview comes later.

Record pay nowhere but in the saved advert.

## 3. Get ready

1. Check the facts this application will use: open conflicts, things to confirm, certificates that run out. `python3 _system/scripts/vault_check.py evidence expiry duplicates` gives a start.
2. Make or refresh the [company profile](company-profiles.md).
3. Write `Fit grid.md`, one row for each thing they ask for:

   | What they ask for | Fit | Evidence | Gap, and how to handle it |
   |---|---|---|---|
   | Three years of river monitoring | met | [[Calderbrook Water - Water Quality Scientist]] | |
   | Full driving licence | partly | [[Confirmations]] | Passed the test, licence card on its way: say so if asked |
   | Experience of installing telemetry | not met | [[Confirmations]] | Has used the data every day, never installed a station. Not in the CV. One honest sentence in the letter, if the owner agrees |

   Use `met`, `partly` or `not met`. Every `met` has a link. A row without evidence is a question for the owner before it is a gap.

**Stop here if something they require is not met, or if an answer from the owner could change the grid.** Show it in short, with your honest view of the chances and the questions that could turn a gap into a fit, and let them decide whether to go on. If everything they require is met, go on, and show the grid when you hand over.

## 4. Write and build

Follow [CVs and letters](cvs-and-letters.md). Start from the standing CV of the nearest role family. Write answers for the form in one file, `Form answers.md`: each question, its limit, and the answer.

What the owner tells you on the way goes on the notes first. If it would help in every application of this kind, as a driving licence does, add it to the standing CV as well.

## 5. Hand it over

Give the owner, in this order:

1. what they have to decide or confirm before it goes;
2. the files, and where they are;
3. what the advert asks for that is not in the CV, because there is no evidence for it;
4. what to fill in on the form, field by field. Sites that fill in a form from the CV often get dates and job titles wrong, so every field needs a look;
5. the closing date, with its time zone.

## 6. After it is sent

- **"I've sent it":** ask whether these files went out as they are, and what they answered on the form. If they changed something, save their version here, because that is what the interviewer will have. Set `stage: submitted` and `applied`, and `follow-up` to the day the employer gave for an answer or for interviews, or else to two weeks after the closing date. If the job has a line in `Job leads.md`, move it to Sent. From now on the files in this folder stay as they went out.
- **An interview:** set the stage, and go to [interviews](interviews.md).
- **A result:** set the stage and `outcome`, and write down what they said. If there was no reason, suggest asking for feedback, and offer a draft.
- **A fact turns out to be wrong:** correct the note first, then rebuild what hasn't been sent. Search the sent files for it too. If none of them states it, tell the owner so, and nothing more is needed. In the note of every application that went out with the mistake, write what was wrong and what to say about it. The owner decides whether to tell the employer now. Put it in the interview preparation under "Put right if it comes up".
