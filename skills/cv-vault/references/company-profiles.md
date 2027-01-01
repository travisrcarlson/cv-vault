# Company profiles

What the owner should know about an employer before writing to them or sitting opposite them. One for each organisation, in its note in `wiki/organisations/`, under `## Company profile`. `Template - Organisation.md` has the headings.

## Make or refresh it

1. Read the employer's own pages first: about, values or ethos, strategy, latest annual report, careers, and the team with the vacancy. Then official records and established news from the last year or so.
2. Fill in the headings:
   - **At a glance:** what they do, size, places, who leads them.
   - **Mission and ethos:** what they say they stand for, in your own words, and what they do that shows it.
   - **What they look for:** how they choose people, from the advert, their careers pages and their interview advice.
   - **The team:** the part the owner would work in, and what it is busy with.
   - **Useful news:** a table with the date, what happened, and why it matters to the owner. Bad news as well as good.
   - **Practical points:** steps and timing of the process, tests, checks, rules on AI.
   - **Talking points** and **Questions to ask them.**
3. Set `profile-checked` to today, `in-one-line` to what they are, and `main-obstacle` to the biggest thing in the owner's way there. `views/Companies.base` lists all three.
4. Put what you couldn't check in a To confirm callout.

It is done when `python3 _system/scripts/vault_check.py profiles` finds nothing, and every fact has a link and, where it can change, a date.

## Rules

- These are facts about the outside world, so the evidence ranks don't apply. A link does: mark it *(opened)* only if you read that page on the `profile-checked` date. If you worked from a copy the owner gave you, say so at the top. Where the copy has no address for something, name the copy and its date, and don't borrow another page's address.
- Retell news in a sentence or two and link it. Don't paste articles in.
- Name opinion pieces, anonymous reviews and weak sources for what they are.
- Public leaders by name and position only, and nothing private about anyone. No pay figures.
- A profile is fresh for 60 days (`profile-days` in the settings). Refresh an older one before an application or an interview, and read the news again the day before an interview.

## Use it

Write to what the employer does and needs, in plain words. Don't quote its slogans back at it: every other applicant does.
