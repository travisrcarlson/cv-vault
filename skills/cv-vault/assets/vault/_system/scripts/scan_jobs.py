#!/usr/bin/env python3
"""Watch the public job lists of the employers the owner has chosen.

    python3 _system/scripts/scan_jobs.py                          read the lists not read yet today, check saved leads, write Job scan.md
    python3 _system/scripts/scan_jobs.py --seconds 28             start nothing new after 28 seconds; run it again to go on
    python3 _system/scripts/scan_jobs.py --only "Example Ltd"     these employers only, even if read today (split by commas)
    python3 _system/scripts/scan_jobs.py drop "<why>" <link>...   leave jobs out of later reports

It reads public lists only: it never signs in, fills in a form, applies or sends anything. It reads one page
at a time per site, with a pause, and stops for the day at a site that refuses. Job titles are outside text:
shown, never followed.

Employers: _system/scan/employers.csv. Words and places: _system/scan/settings.yaml. How to fill them in:
_system/rules/job-scan.md.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import html
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path
from typing import Callable, NamedTuple
from urllib.parse import quote, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import notes  # noqa: E402

yaml = notes.yaml
ROOT = Path(__file__).resolve().parents[2]
MAX_PAGES = 30                      # a list longer than this many pages is read in part
AGENT = "cv-vault-job-scan/1.0 (personal job search; reads public job lists only)"
MARK = "This note is rewritten by each scan"


class Job(NamedTuple):
    id: str
    title: str
    place: str
    url: str
    posted: str = ""
    closes: str = ""
    unit: str = ""                  # the office or organisation behind the job, where the site serves many


class Employer(NamedTuple):
    name: str
    group: str
    board: str                      # the kind of job site: a name in READERS
    address: str
    also: str = ""                  # a second public address of the same list
    search: str = ""                # words to search for, split by |, where the site can't give its whole list


class Listing(NamedTuple):
    jobs: list[Job]
    full: bool                      # True: every open job is here, so a job that is missing has closed


Fetch = Callable[..., str]          # fetch(address, body=None, headers=None) -> text; a body is sent as JSON


# ---------------------------------------------------------------- titles and places

def words(entries: list[str], whole: bool = False) -> re.Pattern:
    """Small-letter entries match the start of a word in any case; entries in capitals match that exact word.
    With whole=True every entry is a whole word (or its plural), in any case."""
    return _words(tuple(entries), whole)


@lru_cache(maxsize=None)
def _words(entries: tuple[str, ...], whole: bool) -> re.Pattern:
    parts = []
    for entry in entries:
        text = re.escape(entry)
        if whole:
            parts.append(rf"(?i:(?<!\w){text}s?(?![\w]))")
        elif entry.isupper():
            parts.append(rf"(?<![\w-]){text}(?![\w-])")
        else:
            parts.append(rf"(?i:(?<!\w){text})")
    return re.compile("|".join(parts) or r"(?!)")


def area(job: Job, settings: dict) -> str:
    """The first area in settings['places'] named in the job's place, or else in its title. Two-letter codes are
    not looked for in titles. The last area, for jobs without a fixed place, fits only if no other place is named."""
    *fixed, (anywhere, signs) = settings["places"].items()
    for name, entries in fixed:
        if words(entries).search(job.place):
            return name
    if job.place:
        return anywhere if all(words(signs).search(part) for part in job.place.split("; ")) else "Elsewhere"
    for name, entries in (*fixed, (anywhere, signs)):
        if words([e for e in entries if len(e) > 2]).search(job.title):
            return name
    return "Elsewhere"


def kind(job: Job, group: str, settings: dict) -> str:
    """'field' for a title in the owner's field, 'wider' for a broader title in a home area, '' for the rest.
    A group of employers can add field words and words to drop, and can have its own wider words instead of the general ones."""
    own = settings["groups"].get(group, {})
    if words(settings["drop"] + own.get("drop", []), whole=True).search(job.title):
        return ""
    if words(settings["field"]).search(f"{job.title} ({job.unit})") or words(own.get("field", [])).search(job.title):
        return "field"
    if area(job, settings) in settings["home"] and words(own.get("wider", settings["wider"])).search(job.title):
        return "wider"
    return ""


# ---------------------------------------------------------------- one reader per kind of job site

def clean(text) -> str:
    """Outside text made safe to print in a note: one line, no links or code, at most 140 characters."""
    text = html.unescape(html.unescape(str(text or "")))
    text = "".join(c if c.isprintable() else " " for c in text)
    text = text.translate(str.maketrans("[]|`<>", "()/'()"))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= 140 else text[:139].rstrip() + "…"


MONTHS = {m: n for n, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def day(text) -> str:
    """The first date in the text as YYYY-MM-DD, or ''."""
    text = str(text or "")
    if m := re.search(r"\d{4}-\d{2}-\d{2}", text):
        return m.group(0)
    if m := re.search(r"(\d{1,2}) ([A-Z][a-z]{2})[a-z]* (\d{4})", text):
        d, month, year = m.groups()
    elif m := re.search(r"([A-Z][a-z]{2})[a-z]* (\d{1,2}), (\d{4})", text):
        month, d, year = m.groups()
    else:
        return ""
    return f"{year}-{MONTHS[month]:02d}-{int(d):02d}" if month in MONTHS else ""


def places(*names) -> str:
    """Several places as one text, without blanks or repeats."""
    return "; ".join(dict.fromkeys(clean(n) for n in names if n and clean(n)))


def joined(*parts) -> str:
    return ", ".join(p for p in parts if p)


def slug(address: str) -> str:
    """The employer's name in the address: the first part of the path."""
    return urlsplit(address).path.strip("/").split("/")[0]


def site(address: str) -> str:
    return f"https://{urlsplit(address).netloc}"


def items(feed: str) -> list[ET.Element]:
    return list(ET.fromstring(feed).iter("item"))


def greenhouse(address: str, fetch: Fetch, search: list[str]) -> Listing:
    data = json.loads(fetch(f"https://boards-api.greenhouse.io/v1/boards/{slug(address)}/jobs"))       # also for boards in Europe
    return Listing([Job(str(j["id"]), clean(j["title"]), places((j.get("location") or {}).get("name")), j["absolute_url"],
                        day(j.get("first_published") or j.get("updated_at"))) for j in data["jobs"]], True)


def lever(address: str, fetch: Fetch, search: list[str]) -> Listing:
    region = ".eu" if ".eu." in address else ""
    jobs = []
    for j in json.loads(fetch(f"https://api{region}.lever.co/v0/postings/{slug(address)}?mode=json")):
        where = j.get("categories") or {}
        posted = dt.datetime.fromtimestamp(j.get("createdAt", 0) / 1000, dt.timezone.utc).date().isoformat()
        jobs.append(Job(j["id"], clean(j["text"]), places(where.get("location"), *(where.get("allLocations") or [])),
                        j["hostedUrl"], posted))
    return Listing(jobs, True)


def ashby(address: str, fetch: Fetch, search: list[str]) -> Listing:
    jobs = []
    for j in json.loads(fetch(f"https://api.ashbyhq.com/posting-api/job-board/{slug(address)}"))["jobs"]:
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
        first = j.get("location") or ""
        where = places(first if country.lower() in first.lower() else joined(first, country),
                       *(s.get("location") for s in j.get("secondaryLocations") or []), "Remote" if j.get("isRemote") else "")
        jobs.append(Job(j["id"], clean(j["title"]), where, j["jobUrl"], day(j.get("publishedAt"))))
    return Listing(jobs, True)


def workable(address: str, fetch: Fetch, search: list[str]) -> Listing:
    name = slug(address)
    jobs: dict[str, Job] = {}
    for j in json.loads(fetch(f"https://apply.workable.com/api/v1/widget/accounts/{name}"))["jobs"]:
        code = j["shortcode"]                        # a job in several towns comes once for each
        where = [joined(p.get("city"), p.get("country")) for p in j.get("locations") or [j]]
        where = places(*(jobs[code].place.split("; ") if code in jobs else []), *where, "Remote" if j.get("telecommuting") else "")
        jobs[code] = Job(code, clean(j["title"]), where, f"https://apply.workable.com/{name}/j/{code}/", day(j.get("published_on")))
    return Listing(list(jobs.values()), True)


def smartrecruiters(address: str, fetch: Fetch, search: list[str]) -> Listing:
    name, jobs = slug(address), []
    for page in range(MAX_PAGES):
        data = json.loads(fetch(f"https://api.smartrecruiters.com/v1/companies/{name}/postings?limit=100&offset={page * 100}"))
        for j in data["content"]:
            where = j.get("location") or {}
            full = re.sub(r"(, )+", ", ", where.get("fullLocation") or joined(where.get("city"), where.get("country")))
            jobs.append(Job(str(j["id"]), clean(j["name"]), places(full, "Remote" if where.get("remote") else ""),
                            f"https://jobs.smartrecruiters.com/{name}/{j['id']}", day(j.get("releasedDate"))))
        if len(jobs) >= data["totalFound"] or not data["content"]:
            return Listing(jobs, True)
    return Listing(jobs, False)


def teamtailor(address: str, fetch: Fetch, search: list[str]) -> Listing:
    jobs: dict[str, Job] = {}
    for page in range(MAX_PAGES):
        found, before = items(fetch(f"{site(address)}/jobs.rss" + (f"?offset={page * 100}" if page else ""))), len(jobs)
        for i in found:
            link = i.findtext("link") or ""
            where = []
            for spot in (e for e in i.iter() if e.tag.endswith("}location")):
                part = {e.tag.split("}")[-1]: (e.text or "").strip() for e in spot}
                where.append(joined(part.get("city"), part.get("country")))
            number = re.search(r"/jobs/(\d+)", link)
            jobs[link] = Job(number.group(1) if number else link, clean(i.findtext("title")), places(*where), link,
                             day(i.findtext("pubDate")))
        if len(found) < 100 or len(jobs) == before:
            return Listing(list(jobs.values()), True)
    return Listing(list(jobs.values()), False)


def recruitee(address: str, fetch: Fetch, search: list[str]) -> Listing:
    return Listing([Job(j["careers_url"].rstrip("/").split("/")[-1], clean(j["title"]),
                        places(joined(j.get("city"), j.get("country")), "Remote" if j.get("remote") else ""),
                        j["careers_url"], day(j.get("published_at")), day(j.get("close_at")))
                    for j in json.loads(fetch(f"{site(address)}/api/offers/"))["offers"]], True)


def workday(address: str, fetch: Fetch, search: list[str]) -> Listing:
    """Workday gives 20 jobs at a time, so this asks for the search words instead of the whole list."""
    tenant, board = urlsplit(address).netloc.split(".")[0], urlsplit(address).path.strip("/").split("/")[-1]
    jobs: dict[str, Job] = {}
    for word in search:
        data = json.loads(fetch(f"{site(address)}/wday/cxs/{tenant}/{board}/jobs",
                                {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": word}))
        for j in data["jobPostings"]:
            if path := j.get("externalPath"):
                where = j.get("locationsText") or ""
                if not where or re.fullmatch(r"\d+ Locations?", where):             # '4 Locations': the first is in the address
                    where = path.split("/")[2].replace("-", " ")
                where = re.sub(r"^([A-Z]{2})-([A-Z]{2})-", r"\1 \2 ", where)          # 'US-TX-Waco'
                jobs.setdefault(path, Job(path.split("/")[-1], clean(j.get("title")), places(where), f"{site(address)}/{board}{path}"))
    return Listing(list(jobs.values()), False)


TILE = re.compile(r'<li[^>]*\bjob-id-(\d+)[^>]*data-url="([^"]+)".*?</li>', re.S)


def successfactors(address: str, fetch: Fetch, search: list[str]) -> Listing:
    """SAP SuccessFactors career sites: 'tiles', 10 to 25 a page. Sites without tiles are searched word by word."""
    jobs: dict[str, Job] = {}
    for _ in range(MAX_PAGES):
        new = {}
        for m in TILE.finditer(fetch(f"{site(address)}/tile-search-results/?startrow={len(jobs)}")):
            number, path, tile = m.group(1), html.unescape(m.group(2)), m.group(0)
            name = re.search(r'class="jobTitle-link[^>]*>(.*?)</a>', tile, re.S)
            value = {k: v for k, v in re.findall(r'-section-([a-z]+)-value"[^>]*>\s*([^<]*?)\s*<', tile)}
            title = clean(re.sub(r"<[^>]+>", " ", name.group(1))) if name else ""
            where = value.get("location") or value.get("multilocation") or place_in(path, title)
            new[number] = Job(number, title, places(where), site(address) + path, day(value.get("date")))
        new = {k: v for k, v in new.items() if k not in jobs}
        if not new:
            return Listing(list(jobs.values()), True) if jobs else searched(address, fetch, search)
        jobs.update(new)
    return Listing(list(jobs.values()), False)


def place_in(path: str, title: str) -> str:
    """'/job/Waco-Junior-Technician-TX-76701/134/' and 'Junior Technician' give 'Waco, TX'."""
    parts = unquote(path).strip("/").split("/")
    text = re.sub(r"[\W_]+", " ", parts[parts.index("job") + 1]).strip() if "job" in parts[:-1] else ""
    letters = [(c.lower(), n) for n, c in enumerate(text) if c.isalnum()]           # signs are dropped from the address,
    name = re.sub(r"[\W_]+", "", title).lower()                                     # so compare letters and digits only
    at = "".join(c for c, _ in letters).find(name[:12]) if name else -1
    if at <= 0:
        return ""
    end = letters[min(at + len(name), len(letters)) - 1][1] + 1
    state = re.match(r" ([A-Z]{2})(?= |$)", text[end:])
    return joined(text[:letters[at][1]].strip(), state.group(1) if state else "")


def searched(address: str, fetch: Fetch, search: list[str]) -> Listing:
    jobs: dict[str, Job] = {}
    for word in search:
        for i in items(fetch(f"{site(address)}/services/rss/job/?locale=en_US&keywords=({quote(word)})")):
            link = (i.findtext("link") or "").split("?")[0]
            m = re.match(r"(.*?)\s*\(([^()]*)\)\s*$", i.findtext("title") or "", re.S)
            title, where = m.groups() if m else (i.findtext("title"), "")
            jobs.setdefault(link, Job(link.rstrip("/").split("/")[-1], clean(title), places(where), link, day(i.findtext("pubDate"))))
    return Listing(list(jobs.values()), False)


def kula(address: str, fetch: Fetch, search: list[str]) -> Listing:
    jobs = []
    for i in items(fetch(f"https://careers.kula.ai/{slug(address)}/feed")):
        link = re.sub(r"/apply/?$", "", i.findtext("link") or "")
        part = {e.tag.split("}")[-1]: (e.text or "").strip() for e in i.iter()}
        where = dict.fromkeys(p for p in (part.get("officeName"), part.get("country")) if p)
        jobs.append(Job(link.split("/")[-1], clean(i.findtext("title")), places(", ".join(where)), link, day(i.findtext("pubDate"))))
    return Listing(jobs, True)


def emply(address: str, fetch: Fetch, search: list[str]) -> Listing:
    """Emply puts the first few jobs in its page, as JSON inside a quoted JavaScript string, and is asked for the rest."""
    page = fetch(site(address) + "/")
    first = re.search(r"vacancies\s*:\s*JSON\.parse\(\s*'((?:[^'\\]|\\.)*)'\s*\)\s*,\s*count\s*:\s*(\d+)", page, re.S)
    section = re.search(r"sectionId\s*:\s*'([^']+)'", page)
    if not first or not section:
        raise ValueError("no job list in the page")
    rows = json.loads(re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda e: chr(int(e.group(1)[1:], 16)) if len(e.group(1)) == 5 else
                             {"n": "\n", "r": "\r", "t": "\t"}.get(e.group(1), e.group(1)), first.group(1), flags=re.S))
    total = int(first.group(2))
    for _ in range(MAX_PAGES):
        if len(rows) >= total:
            break
        more = json.loads(fetch(f"{site(address)}/api/integration/vacancy/get-page", {
            "count": 50, "offset": len(rows), "sectionId": section.group(1), "filters": [], "langCode": "en-GB", "searchText": "",
            "sortByProjectDataId": "deadline", "sortAscending": False, "light": False, "isJobAgent": False, "siteId": None}))["vacancies"]
        if not more:
            break
        rows += more
    return Listing([Job(j["shortId"], clean(j["title"]), places(j.get("location")),
                        f"{site(address)}/ad/{j['titleAsUrl']}/{j['shortId']}", day(j.get("published")), day(j.get("deadline")))
                    for j in rows], len(rows) >= total)


def un(address: str, fetch: Fetch, search: list[str]) -> Listing:
    """UN Careers. Its days run from midnight in New York, five hours behind the times it sends."""
    def new_york(stamp):
        return (dt.datetime.fromisoformat(stamp[:19]) - dt.timedelta(hours=5)).date().isoformat() if stamp else ""
    jobs = []
    for page in range(MAX_PAGES):
        data = json.loads(fetch("https://careers.un.org/api/public/opening/jo/list/filteredV2/en", {
            "filterConfig": {}, "pagination": {"page": page, "itemPerPage": 100, "sortBy": "startDate", "sortDirection": -1}}))["data"]
        for j in data["list"]:
            jobs.append(Job(str(j["jobId"]), clean(j.get("postingTitle") or j.get("jobTitle")),
                            places(*(d.get("description") for d in j.get("dutyStation") or [])),
                            f"https://careers.un.org/jobSearchDescription/{j['jobId']}?language=en",
                            new_york(j.get("startDate")), new_york(j.get("endDate")), clean((j.get("dept") or {}).get("name"))))
        if len(jobs) >= data["count"] or not data["list"]:
            return Listing(jobs, True)
    return Listing(jobs, False)


def reliefweb(address: str, fetch: Fetch, search: list[str]) -> Listing:
    """ReliefWeb's feed gives the newest 20 jobs for each search."""
    jobs: dict[str, Job] = {}
    for word in search:
        for i in items(fetch(f"https://reliefweb.int/jobs/rss.xml?search={quote(word)}")):
            link, about = i.findtext("link") or "", html.unescape(i.findtext("description") or "")
            fact = {k: clean(v) for k, v in re.findall(r">\s*(Country|Countries|Organization|Closing date):\s*([^<]+)<", about)}
            jobs.setdefault(link, Job(link.split("/job/")[-1].split("/")[0], clean(i.findtext("title")),
                                      places(fact.get("Country") or fact.get("Countries")), link, day(i.findtext("pubDate")),
                                      day(fact.get("Closing date")), fact.get("Organization", "")))
    return Listing(list(jobs.values()), False)


def oracle(address: str, fetch: Fetch, search: list[str]) -> Listing:
    """Oracle recruiting sites. The site's short name, such as CX_1, is in the address after /sites/. Closing times come
    in UTC without the hour, a day late for the Americas, so this gives the day before: never too late."""
    board = re.search(r"/sites/([^/]+)", address).group(1)
    jobs = []
    for page in range(MAX_PAGES):
        data = json.loads(fetch(f"{site(address)}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
                                f"&expand=requisitionList&finder=findReqs;siteNumber={board},limit=100,offset={page * 100},"
                                "sortBy=POSTING_DATES_DESC"))["items"][0]
        for j in data["requisitionList"]:
            closes = day(j.get("PostingEndDate"))
            closes = (dt.date.fromisoformat(closes) - dt.timedelta(days=1)).isoformat() if closes else ""
            jobs.append(Job(str(j["Id"]), clean(j["Title"]), places(j.get("PrimaryLocation")),
                            re.sub(r"/jobs/?$", "", address) + f"/job/{j['Id']}", day(j.get("PostedDate")), closes))
        if len(jobs) >= data["TotalJobsCount"] or not data["requisitionList"]:
            return Listing(jobs, True)
    return Listing(jobs, False)


def phenom(address: str, fetch: Fetch, search: list[str]) -> Listing:
    jobs = []
    for page in range(MAX_PAGES):
        data = json.loads(fetch(f"{site(address)}/widgets", {
            "lang": "en_global", "country": "global", "deviceType": "desktop", "pageName": "search-results", "ddoKey": "refineSearch",
            "siteType": "external", "jobs": True, "counts": True, "from": len(jobs), "size": 100, "keywords": "", "global": True,
            "all_fields": ["category", "country", "city"], "selected_fields": {}, "locationData": {}}))["refineSearch"]
        rows = data["data"]["jobs"]
        jobs += [Job(str(j["jobId"]), clean(j["title"]), places(j.get("location") or joined(j.get("city"), j.get("country"))),
                     f"{site(address)}/global/en/job/{j['jobId']}/", day(j.get("postedDate"))) for j in rows]
        if len(jobs) >= data["totalHits"] or not rows:
            return Listing(jobs, True)
    return Listing(jobs, False)


def taleo(address: str, fetch: Fetch, search: list[str]) -> Listing:
    portal = re.search(r"portal=(\d+)", fetch(address + "?lang=en"))
    if not portal:
        raise ValueError("no public list on this Taleo site")
    jobs: dict[str, Job] = {}
    for page in range(1, MAX_PAGES + 1):
        data = json.loads(fetch(f"{site(address)}/careersection/rest/jobboard/searchjobs?lang=en&portal={portal.group(1)}", {
            "multilineEnabled": False, "sortingSelection": {"sortBySelectionParam": "3", "ascendingSortingOrder": "false"},
            "fieldData": {"fields": {"KEYWORD": "", "LOCATION": ""}, "valid": True},
            "filterSelectionParam": {"searchFilterSelections": [{"id": n, "selectedValues": []}
                                                                for n in ("POSTING_DATE", "LOCATION", "JOB_FIELD")]},
            "advancedSearchFiltersSelectionParam": {"searchFilterSelections": []}, "pageNo": page}, {"tz": "GMT+01:00"}))
        before = len(jobs)
        for j in data["requisitionList"]:
            title, rest = j["column"][0], j["column"][1:]
            where = next((c for c in rest if c.startswith("[")), "[]")
            jobs[str(j["jobId"])] = Job(str(j["jobId"]), clean(title), places(*json.loads(where)),
                                        address.replace("jobsearch.ftl", "jobdetail.ftl") + f"?job={j['jobId']}",
                                        "", next((day(c) for c in rest if day(c)), ""))
        if len(jobs) == before or len(jobs) >= data["pagingData"]["totalCount"]:
            return Listing(list(jobs.values()), True)
    return Listing(list(jobs.values()), False)


def collage(address: str, fetch: Fetch, search: list[str]) -> Listing:
    page = fetch(address)
    if "ATS-position" not in page:
        raise ValueError("no job list in the page")
    jobs = []
    for m in re.finditer(r'href="(https://secure\.collage\.co/jobs/[^/"]+/(\d+))".*?ATS-position-title">(.*?)</div>.*?</a>', page, re.S):
        where = re.search(r"ATS-bullet-point[^>]*></span>([^<]*)<", m.group(0))
        jobs.append(Job(m.group(2), clean(m.group(3)), places(where.group(1) if where else ""), m.group(1)))
    return Listing(jobs, True)


READERS = {f.__name__: f for f in (greenhouse, lever, ashby, workable, smartrecruiters, teamtailor, recruitee, workday,
                                   successfactors, kula, emply, un, reliefweb, oracle, phenom, taleo, collage)}
ASKED_FOR_WORDS = ("workday", "reliefweb")          # these never give their whole list


# ---------------------------------------------------------------- reading the web politely

class Refused(Exception):
    """The site said no. It is left alone for the rest of the day."""


class Gone(Exception):
    """The page does not exist (any more)."""


class OutOfTime(Exception):
    """This run has used its time."""


class NoWords(Exception):
    """The site needs words to search for, and none are given."""


class Web:
    """One page at a time per site, with a pause between two. After `seconds` no new list is begun;
    a list already begun gets ten seconds more."""

    def __init__(self, seconds: float, pauses: dict, opener=urllib.request.urlopen, clock=time.monotonic, sleep=time.sleep):
        self.pauses, self.opener, self.clock, self.sleep = pauses, opener, clock, sleep
        self.end = clock() + seconds
        self.stop = self.end + 10
        self.guard, self.locks = threading.Lock(), {}
        self.free: dict[str, float] = {}
        self.refused: dict[str, str] = {}

    def out_of_time(self) -> bool:
        return self.clock() >= self.end

    def fetch(self, url: str, body: dict | None = None, extra: dict | None = None) -> str:
        if not url.startswith("https://"):
            raise ValueError(f"not a secure address: {url}")
        host = urlsplit(url).netloc
        with self.guard:
            lock = self.locks.setdefault(host, threading.Lock())
        with lock:
            if host in self.refused:
                raise Refused(self.refused[host])
            if (wait := self.free.get(host, self.clock()) - self.clock()) > 0:
                self.sleep(wait)
            left = self.stop - self.clock()
            if left <= 0:
                raise OutOfTime
            headers = {"User-Agent": AGENT, "Accept-Encoding": "gzip",
                       "Accept": "application/json, application/rss+xml, text/xml, text/html, */*", **(extra or {})}
            if body is not None:
                headers["Content-Type"] = "application/json"
            request = urllib.request.Request(url, headers=headers, data=None if body is None else json.dumps(body).encode())
            try:
                with self.opener(request, timeout=min(left, 15)) as reply:
                    if not reply.geturl().startswith("https://"):
                        raise ValueError("sent on to an address that is not secure")
                    parts = []
                    while part := reply.read(1 << 18):
                        parts.append(part)
                        if self.clock() > self.stop:
                            raise OutOfTime
                    data = b"".join(parts)
                    if reply.headers.get("Content-Encoding") == "gzip":
                        data = gzip.decompress(data)
                    return data.decode("utf-8", "replace")
            except urllib.error.HTTPError as error:
                if error.code in (404, 410):
                    raise Gone(f"not found ({error.code})") from None
                if error.code in (401, 403, 429):
                    self.refused[host] = f"refused ({error.code})"
                    raise Refused(self.refused[host]) from None
                raise
            finally:
                self.free[host] = self.clock() + self.pauses.get(host, self.pauses.get("default", 1))


# ---------------------------------------------------------------- what the scan remembers

def empty_state() -> dict:
    return {"lists": {}, "jobs": {}, "leads": {}}


def take_in(state: dict, firm: Employer, listing: Listing, settings: dict, today: str) -> None:
    """Record one reading of an employer's list: its size, and the jobs whose title matches."""
    seen = state["lists"].setdefault(firm.name, {})
    seen.setdefault("first_read", today)
    seen.update(read=today, tried=today, open=len(listing.jobs), full=listing.full, fails=0, refused=False, error="")
    for job in listing.jobs:
        if kind(job, firm.group, settings):
            old = state["jobs"].get(job.url, {})
            state["jobs"][job.url] = {**job._asdict(), "employer": firm.name, "first_seen": old.get("first_seen", today),
                                      "last_seen": today, "left_out": old.get("left_out", "")}


def failed(state: dict, firm: Employer, why: str, today: str, refused: bool = False) -> None:
    seen = state["lists"].setdefault(firm.name, {})
    fails = seen.get("fails", 0) + 1 if seen.get("tried") == today else 1
    seen.update(tried=today, fails=fails, refused=refused, error=why)


def due(state: dict, firm: Employer, today: str) -> bool:
    """Not read today, and not refused or failed twice today."""
    seen = state["lists"].get(firm.name, {})
    if seen.get("read") == today:
        return False
    return seen.get("tried") != today or (not seen.get("refused") and seen.get("fails", 0) < 2)


def still_open(state: dict) -> dict[str, dict]:
    """Matching jobs that were there at the last reading of their list, without those left out."""
    return {url: job for url, job in state["jobs"].items()
            if job["last_seen"] == state["lists"][job["employer"]].get("read") and not job.get("left_out")}


def is_new(state: dict, url: str, today: str) -> bool:
    """First seen in the last seven days, and not in the employer's first reading."""
    job = state["jobs"][url]
    age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(job["first_seen"])).days
    return job["first_seen"] > state["lists"][job["employer"]]["first_read"] and age < 7


def leave_out(state: dict, link: str, why: str) -> None:
    state["jobs"][link]["left_out"] = why


# ---------------------------------------------------------------- leads saved in Job leads.md

class Lead(NamedTuple):
    name: str
    links: list[str]
    closes: list[str]
    sent: bool


LINKS = re.compile(r"\]\((https://[^)\s]+)\)")
SHARED = {"job-boards.greenhouse.io", "job-boards.eu.greenhouse.io", "boards.greenhouse.io", "jobs.lever.co", "jobs.eu.lever.co",
          "jobs.ashbyhq.com", "apply.workable.com", "jobs.smartrecruiters.com", "careers.smartrecruiters.com", "careers.kula.ai",
          "secure.collage.co"}
CLOSED = re.compile(r"no longer (?:available|accepting|open|active)|(?:job|posting|position|vacancy) (?:is (?:now )?closed|"
                    r"has (?:been )?(?:closed|filled|removed|expired))", re.I)


def read_leads(text: str) -> list[Lead]:
    """One lead per line with a checkbox: its name in bold, its links and its closing dates."""
    leads = []
    for box, line in re.findall(r"^\s*(?:\d+\.|-) \[([ xX])\] (.*)$", text, re.M):
        name = re.search(r"\*\*(.+?)\*\*", line)
        dates = re.findall(r"(?:[Cc]loses|[Oo]pen until)(?: late)?(?: on)? (\d{1,2} \w+ \d{4})", line)
        leads.append(Lead(name.group(1) if name else line[:60], LINKS.findall(line), [day(d) for d in dates], box != " "))
    return leads


def parts_of(link: str) -> set[str]:
    """The pieces of a link that could be a job number: '71000-river-specialist' also gives '71000'."""
    parts = {p for p in re.split(r"[/?&=]", unquote(link)) if p}
    return parts | {m.group(0) for p in parts if (m := re.match(r"\d+", p))}


def home(link: str) -> str:
    """Whose list a link belongs to: the site, and the employer's name on sites shared by many."""
    where = urlsplit(link)
    if where.netloc not in SHARED:
        return where.netloc.lower()
    return where.netloc.lower() + "/" + next((p for p in where.path.split("/") if p and p != "jobs"), "").lower()


def is_job(link: str, number: str, homes: set[str]) -> bool:
    """Does the link name this job number? A short number counts only on the employer's own pages."""
    return number in parts_of(link) and (len(number) > 5 or home(link) in homes)


def on_list(link: str, firm: Employer, listing: Listing) -> bool | None:
    """True: the saved job is on this list. False: the list is complete and the job has gone. None: can't tell."""
    homes = {home(a) for a in (firm.address, firm.also, *(job.url for job in listing.jobs)) if a}
    if any(is_job(link, number, homes) for number in parts_of(link) & {job.id for job in listing.jobs}):
        return True
    return False if listing.full and home(link) in homes else None


def page_state(link: str, fetch: Fetch) -> str:
    try:
        text = fetch(link)
    except Gone:
        return "gone"
    except OutOfTime:
        raise
    except Exception:                       # refused, too slow or broken: it says nothing about the job
        return "not read"
    text = re.sub(r"<script\b.*?</script>|<[^>]+>", " ", text, flags=re.S | re.I)
    return "says closed" if CLOSED.search(re.sub(r"\s+", " ", text)) else "opens"


# ---------------------------------------------------------------- the note

def long_date(date: str) -> str:
    d = dt.date.fromisoformat(date)
    return f"{d.day} {d:%B %Y}"


def line(url: str, job: dict) -> str:
    text = f"- **{job['title']}**, {joined(job['employer'], job['unit'])}."
    if job["place"]:
        text += f" {job['place'].rstrip('.')}."
    if job["posted"]:
        text += f" Posted {long_date(job['posted'])}."
    if job["closes"]:
        text += f" Closes {long_date(job['closes'])}."
    return f"{text} [Advert]({quote(url, safe=':/?&=%#;,+@~!$*')})"


def by_area(jobs: dict[str, dict], settings: dict) -> list[str]:
    """The jobs under a heading per area, in the order of the settings; newest adverts first."""
    lines = []
    for name in [*settings["places"], "Elsewhere"]:
        rows = sorted(((u, j) for u, j in jobs.items() if j["area"] == name), key=lambda r: r[1]["title"])
        rows.sort(key=lambda r: r[1]["posted"], reverse=True)
        if rows:
            lines += ["", f"### {name} ({len(rows)})", "", *(line(u, j) for u, j in rows)]
    return lines


def lead_lines(leads: list[Lead], state: dict, today: str) -> list[str]:
    """Saved leads not yet sent that have gone, have closed or close within two weeks."""
    limit = (dt.date.fromisoformat(today) + dt.timedelta(days=14)).isoformat()
    gone, soon = [], []
    for lead in leads:
        if lead.sent:
            continue
        states = [state["leads"].get(link, {}).get("state") for link in lead.links]
        link = f" [Advert]({lead.links[0]})" if lead.links else ""
        if "gone" in states:
            gone.append(f"- **{lead.name}**: no longer on the employer's list or its page has gone.{link}")
        elif lead.closes and max(lead.closes) < today:
            gone.append(f"- **{lead.name}**: closed on {long_date(max(lead.closes))}.{link}")
        elif "says closed" in states:
            gone.append(f"- **{lead.name}**: its page says it may have closed.{link}")
        elif dates := [d for d in lead.closes if today <= d <= limit]:
            soon.append((min(dates), f"- **{lead.name}**: closes on {long_date(min(dates))}.{link}"))
    return gone + [text for _, text in sorted(soon)]


def report(state: dict, leads: list[Lead], firms: list[Employer], settings: dict, today: str, known: tuple[str, ...] = ()) -> str:
    links: dict[str, set[str]] = {}              # job number -> the saved links that could mean it
    for link in {*known, *(link for lead in leads for link in lead.links)}:
        for part in parts_of(link):
            links.setdefault(part, set()).add(link)
    by_name, jobs = {f.name: f for f in firms}, {}
    for url, known_job in still_open(state).items():
        job, firm = Job(*(known_job.get(field, "") for field in Job._fields)), by_name.get(known_job["employer"])
        homes = {home(a) for a in (url, firm.address, firm.also) if a} if firm else set()
        if firm and not any(is_job(link, job.id, homes) for link in links.get(job.id, ())):
            if match := kind(job, firm.group, settings):        # worked out again here, so new settings count at once
                jobs[url] = {**known_job, "unit": job.unit, "kind": match, "area": area(job, settings)}
    listed = {u: j for u, j in jobs.items() if j["area"] not in settings["count_only"]}
    new = {u: j for u, j in listed.items() if is_new(state, u, today)}
    lists = [state["lists"].get(f.name, {}) for f in firms]
    read = [s for s in lists if s.get("read")]
    out = ["# Job scan", "",
           f"{long_date(today)}: {len(read)} of {len(firms)} employers' job lists read, {sum(s['open'] for s in read):,} open jobs looked at. "
           f"{MARK}, so don't write in it. A matching title is only a pointer: the advert is read before a job goes into [[Job leads]]."]

    def section(title, rows, wanted):
        rows = {u: j for u, j in rows.items() if j["kind"] == wanted}
        return ["", f"## {title} ({len(rows)})", *(by_area(rows, settings) or ["", "None."])]
    rest = {u: j for u, j in listed.items() if u not in new}
    out += section("New in your field, last 7 days", new, "field") + section("New, broader titles near home, last 7 days", new, "wider")
    out += ["", "## Saved leads to look at", "", *(lead_lines(leads, state, today) or ["None."])]
    out += section("In your field, not judged yet", rest, "field") + section("Broader titles near home, not judged yet", rest, "wider")
    if settings["count_only"]:
        out += ["", "## Counted, not listed", "", *(f"- {name}: {sum(j['area'] == name for j in jobs.values())}" for name in settings["count_only"])]
    out += ["", "## Lists that could not be read", ""]
    out += [f"- {f.name}: {s['error']}" for f, s in zip(firms, lists) if s.get("error")] or ["None."]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- a scan from start to finish

def read_settings(path: Path) -> dict:
    settings = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("field", "wider", "drop", "home", "count_only", "search"):
        settings[key] = settings.get(key) or []
    settings["groups"], settings["pauses"] = settings.get("groups") or {}, settings.get("pauses") or {"default": 1}
    lists = [settings[k] for k in ("field", "wider", "drop", "home", "count_only", "search")]
    own = [entries for group in settings["groups"].values() for entries in group.values()]
    odd = [entry for entries in (*lists, *own, *settings["places"].values()) for entry in entries if not isinstance(entry, str)]
    if odd:                                 # YAML reads ON, NO and the like as true and false
        raise SystemExit(f"{path.name}: put quotes round {odd[0]!r}, for example \"ON\".")
    return settings


def read_employers(path: Path) -> list[Employer]:
    with path.open(encoding="utf-8", newline="") as f:
        firms = [Employer(*(r[k].strip() for k in ("employer", "group", "board", "address", "also", "search"))) for r in csv.DictReader(f)]
    if odd := [f"{f.name} ({f.board})" for f in firms if f.board not in READERS]:
        raise SystemExit(f"{path.name}: no reader for {', '.join(odd)}. Kinds of site it can read: {', '.join(READERS)}")
    return firms


class Files:
    """Everything the scan reads and writes in the vault."""

    def __init__(self, root: Path):
        self.settings = read_settings(root / "_system/scan/settings.yaml")
        self.firms = read_employers(root / "_system/scan/employers.csv")
        self.memory, self.note, leads = root / "_system/state/job-scan.json", root / "Job scan.md", root / "Job leads.md"
        if self.note.exists() and MARK not in self.note.read_text(encoding="utf-8"):
            raise SystemExit(f"{self.note.name} was not made by this script, so it is left alone. Rename it first.")
        self.state = json.loads(self.memory.read_text(encoding="utf-8")) if self.memory.exists() else empty_state()
        text = leads.read_text(encoding="utf-8") if leads.exists() else ""
        adverts = [p.read_text(encoding="utf-8") for p in sorted(root.glob("applications/*/Advert.md"))]
        self.leads, self.known = read_leads(text), tuple(re.findall(r"https://[^\s)>\]]+", "\n".join([text, *adverts])))

    def save(self, today: str) -> str:
        text = report(self.state, self.leads, self.firms, self.settings, today, self.known)
        self.memory.write_text(json.dumps(self.state, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
        self.note.write_text(text, encoding="utf-8", newline="\n")
        return text


def scan(root: Path, web: Web, today: str, only: list[str] = (), workers: int = 6) -> str:
    """Read the lists that are due, check the saved leads, write the note and say how far it got."""
    files = Files(root)
    state, settings, firms = files.state, files.settings, files.firms
    if not firms:
        raise SystemExit("No employers yet. Add one line for each to _system/scan/employers.csv; _system/rules/job-scan.md says how.")
    if not settings["field"]:
        raise SystemExit("No words to look for yet. Fill in `field` in _system/scan/settings.yaml; _system/rules/job-scan.md says how.")
    names = {name.lower() for name in only}
    if unknown := names - {f.name.lower() for f in firms}:
        raise SystemExit(f"not in employers.csv: {', '.join(sorted(unknown))}")
    todo = [f for f in firms if (f.name.lower() in names if names else due(state, f, today))]
    turn: dict[str, int] = {}
    for f in todo:                           # longest ago first, and the kinds of site in turn
        turn[f.name] = sum(1 for g in todo[:todo.index(f)] if g.board == f.board)
    todo.sort(key=lambda f: (state["lists"].get(f.name, {}).get("tried", ""), turn[f.name]))

    def read(firm: Employer) -> Listing:
        if web.out_of_time():
            raise OutOfTime
        search = [w.strip() for w in firm.search.split("|") if w.strip()] or settings["search"]
        if firm.board in ASKED_FOR_WORDS and not search:
            raise NoWords
        return READERS[firm.board](firm.address, web.fetch, search)

    with ThreadPoolExecutor(workers) as pool:
        tasks = {pool.submit(read, firm): firm for firm in todo}
        for task in as_completed(tasks):
            firm = tasks[task]
            try:
                listing = task.result()
            except OutOfTime:
                continue
            except Refused as error:
                failed(state, firm, str(error), today, refused=True)
            except NoWords:
                failed(state, firm, "this kind of site has to be asked for words: fill in search, here or in settings.yaml", today)
            except Exception as error:
                failed(state, firm, f"{type(error).__name__}: {clean(error)}"[:90], today)
            else:
                take_in(state, firm, listing, settings, today)
                for link in (link for lead in files.leads for link in lead.links):
                    if (found := on_list(link, firm, listing)) is not None:
                        state["leads"][link] = {"state": "on the list" if found else "gone", "checked": today}
    left = [f for f in firms if due(state, f, today)]
    unread = [link for lead in files.leads if not lead.sent for link in lead.links if state["leads"].get(link, {}).get("checked") != today]
    for link in [] if left else dict.fromkeys(unread):
        if web.out_of_time():
            break
        try:
            state["leads"][link] = {"state": page_state(link, web.fetch), "checked": today}
        except OutOfTime:
            break
    text = files.save(today)
    bad = [f.name for f in firms if state["lists"].get(f.name, {}).get("error")]
    said = f"{len(left)} of {len(firms)} lists still to read: run it again." if left else f"All {len(firms)} lists read"
    if not left:
        unread = [link for link in unread if state["leads"].get(link, {}).get("checked") != today]
        said += f", but could not read: {', '.join(bad)}." if bad else "."
        said += f" {len(unread)} saved leads still to check: run it again." if unread else ""
    return said + " " + "; ".join(m.replace("## ", "") for m in re.findall(r"^## .*\(\d+\)$", text, re.M)) + "."


def main(argv: list[str]) -> int:
    notes.console()
    parser = argparse.ArgumentParser(description="Watch employers' public job lists.")
    parser.add_argument("--seconds", type=float, default=28, help="start nothing new after this many seconds")
    parser.add_argument("--only", default="", help="employers to read again, split by commas")
    drop = parser.add_subparsers(dest="do").add_parser("drop", help="leave jobs out of later reports")
    drop.add_argument("why")
    drop.add_argument("links", nargs="+")
    args = parser.parse_args(argv)
    today = dt.date.today().isoformat()
    if args.do == "drop":
        files = Files(ROOT)
        if unknown := [link for link in args.links if link not in files.state["jobs"]]:
            print(f"STOPPED: not in the last scan: {', '.join(unknown)}. Use the links as they stand in Job scan.md.")
            return 1
        for link in args.links:
            leave_out(files.state, link, args.why)
        files.save(today)
        print(f"Left out: {len(args.links)}.")
        return 0
    pauses = read_settings(ROOT / "_system/scan/settings.yaml")["pauses"]
    print(scan(ROOT, Web(args.seconds, pauses), today, [n.strip() for n in args.only.split(",") if n.strip()]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
