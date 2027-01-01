# Job scan

The scan reads the public job lists of employers the owner has chosen and writes the titles that match into `Job scan.md`. It only reads: it never signs in, applies or sends anything. It runs when the owner asks, and reads each list once a day.

## Set it up

1. **Which employers?** Start with five to ten: ones the owner names, and ones like them that you suggest.
2. **Find each employer's own job list.** Open its careers page, press one of the jobs, and look at the address:

   | `board` | The address looks like |
   |---|---|
   | `greenhouse` | `https://job-boards.greenhouse.io/example` or `https://boards.greenhouse.io/example` |
   | `lever` | `https://jobs.lever.co/example` |
   | `ashby` | `https://jobs.ashbyhq.com/example` |
   | `workable` | `https://apply.workable.com/example` |
   | `smartrecruiters` | `https://careers.smartrecruiters.com/Example` |
   | `teamtailor` | `https://example.teamtailor.com`, or the employer's own address where `/jobs.rss` opens |
   | `recruitee` | `https://example.recruitee.com` |
   | `workday` | `https://example.wd3.myworkdayjobs.com/Careers` |
   | `successfactors` | the employer's own address, where jobs look like `/job/Place-Title/123456/` |
   | `oracle` | `https://example.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs` |
   | `phenom` | the employer's own address, where jobs look like `/global/en/job/12345/` |
   | `taleo` | `https://example.taleo.net/careersection/ex/jobsearch.ftl` |
   | `kula` | `https://careers.kula.ai/example` |
   | `emply` | `https://example.career.emply.com` |
   | `collage` | `https://secure.collage.co/jobs/example` |
   | `un` | `https://careers.un.org`, for the United Nations Secretariat |
   | `reliefweb` | `https://reliefweb.int`, for aid and development work with many employers |

3. **Add a line for each** to `_system/scan/employers.csv`:

   ```
   employer,group,board,address,also,search
   Calderbrook Water,Water,greenhouse,https://job-boards.greenhouse.io/calderbrook,,
   Marlow Vale Rivers Agency,Public,workday,https://marlowvale.wd3.myworkdayjobs.com/Careers,,river|hydrology
   ```

   `group` is free: it lets a group of employers have words of its own. `also` is a second address of the same list, if it has one. `workday` and `reliefweb` can't give their whole list, so they are asked for words: those in `search`, split by `|`, or else `search` in the settings.
4. **Fill in `_system/scan/settings.yaml`** with the owner: words for their field, broader words that count only near home, words never wanted, and the places, home first. The file explains each setting.
5. Run it, and read what it found. Too much means the words are too broad, and nothing means too narrow. Change them and run it again with `--only "<employer>"`.

Employers with no address of these kinds are searched by hand. Keep a list of them in `_system/my-rules.md`, so that none is forgotten.

## Run it

```
python3 _system/scripts/scan_jobs.py
```

It stops starting new lists after 28 seconds and says how many are left. Run it again until it says that all are read. Give it more time at once with `--seconds 100` where your shell allows it. A site that refuses is left alone for that day. Don't try to get round a refusal.

## Judge what it found

A title that matches is only a pointer.

1. Read `Job scan.md`: new jobs first, then "Saved leads to look at".
2. Open each advert that looks right on the employer's own page. Compare it with the notes: what fits, what is missing, and anything that rules the owner out.
3. **Good ones** go under "To look at" in `Job leads.md`, with the next number, in this form, because the scan reads these lines:

   ```
   3. [ ] **River Scientist, Marlow Vale Rivers Agency**, Marlow Vale. **Closes 29 January 2027.** [Advert](https://careers.example.com/jobs/481)
       - Runs the sampling programme for 60 sites. Fits: [[Calderbrook Water - Water Quality Scientist]]. Gap: no telemetry.
   ```

4. **The rest** are left out of later scans: `python3 _system/scripts/scan_jobs.py drop "<why>" "<link>" ["<link>" ...]`.
5. **Saved leads** that have gone or closed move to Closed.
6. Tell the owner about the good ones, best first: what the job is, why it fits, the gap, and the closing date. Put what closes soon on top.

`Job scan.md` is written again by each scan, so write nothing in it.

## When a list can't be read

The reason stands at the end of `Job scan.md`. "not found" mostly means that the employer has moved to another kind of site: find its list again and correct the line. If several employers on the same kind of site fail together, that site has changed, and the script needs a fix. Check for a newer version of the skill, or report it at https://github.com/travisrcarlson/cv-vault/issues, without naming the owner.
