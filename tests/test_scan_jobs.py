"""scan_jobs.py. No test uses the network: feeds are short samples in the shape each site sends. The employers are made up."""
import gzip
import io
import json
import os
import subprocess
import sys
import unittest
import urllib.error

from helpers import VaultCase, notes
import scan_jobs as sj

SETTINGS = {
    "field": ["hydrolog", "water quality", "GIS", "river"],
    "wider": ["safety", "project manager"],
    "groups": {"Charities": {"field": ["programme adviser"], "drop": ["team leader"]}, "Public bodies": {"wider": ["inspector"]}},
    "drop": ["intern", "apprentice"],
    "home": ["Norway", "Ireland", "Anywhere"],
    "count_only": ["United States"],
    "places": {
        "Norway": ["Norway", "Bergen", "Tromsø", "NO"],
        "Ireland": ["Ireland", "Cork", "IE"],
        "United Kingdom": ["United Kingdom", "London"],
        "United States": ["United States", "Denver", "CO", "TX"],
        "Anywhere": ["Remote"],
    },
    "search": ["river", "safety"],
}


def job(title="Hydrologist", place="Bergen, NO", id="1", url="https://x.example/jobs/1", **more):
    return sj.Job(id=id, title=title, place=place, url=url, **more)


class Words(unittest.TestCase):
    def test_small_letters_match_the_start_of_a_word_in_any_case(self):
        rx = sj.words(["hydrolog", "flood risk"])
        self.assertTrue(rx.search("Head of Hydrology"))
        self.assertTrue(rx.search("FLOOD RISK officer"))
        self.assertFalse(rx.search("Ecohydrologist"))

    def test_capitals_match_whole_words_only(self):
        rx = sj.words(["GIS", "NO"])
        self.assertTrue(rx.search("Senior GIS Analyst"))
        self.assertTrue(rx.search("Bergen, NO"))
        self.assertFalse(rx.search("REGISTRAR"))
        self.assertFalse(rx.search("gis"))
        self.assertFalse(rx.search("NO-FRILLS, Berlin"))

    def test_no_words_match_nothing(self):
        self.assertFalse(sj.words([]).search("anything"))


class Sorting(unittest.TestCase):
    def area(self, place, title="Engineer"):
        return sj.area(job(title=title, place=place), SETTINGS)

    def test_area_comes_from_the_place(self):
        self.assertEqual(self.area("Tromsø, Troms, NO"), "Norway")
        self.assertEqual(self.area("Denver, CO"), "United States")
        self.assertEqual(self.area("Cork"), "Ireland")

    def test_home_wins_when_a_job_has_several_places(self):
        self.assertEqual(self.area("Denver, CO; Bergen, NO; London"), "Norway")

    def test_area_falls_back_to_the_title_then_to_elsewhere(self):
        self.assertEqual(self.area("", title="River Strategist - Norway"), "Norway")
        self.assertEqual(self.area("Warsaw"), "Elsewhere")

    def test_two_letter_codes_are_not_looked_for_in_titles(self):
        self.assertEqual(self.area("", title="CHEF DE PROJET, NO"), "Elsewhere")

    def test_remote_counts_as_no_fixed_place_only_when_nothing_else_is_named(self):
        self.assertEqual(self.area("Remote"), "Anywhere")
        self.assertEqual(self.area("Tokyo, Japan; Remote"), "Elsewhere")
        self.assertEqual(self.area("Cork; Remote"), "Ireland")

    def test_field_title_counts_anywhere(self):
        self.assertEqual(sj.kind(job(title="Hydrology Lead", place="Warsaw"), "Water", SETTINGS), "field")

    def test_wider_title_counts_only_at_home(self):
        self.assertEqual(sj.kind(job(title="Safety Adviser", place="Bergen"), "Water", SETTINGS), "wider")
        self.assertEqual(sj.kind(job(title="Safety Adviser", place="Warsaw"), "Water", SETTINGS), "")

    def test_a_group_can_have_words_of_its_own(self):
        self.assertEqual(sj.kind(job(title="Programme Adviser", place="Nairobi"), "Charities", SETTINGS), "field")
        self.assertEqual(sj.kind(job(title="Programme Adviser", place="Nairobi"), "Water", SETTINGS), "")

    def test_a_groups_own_wider_words_replace_the_general_ones(self):
        self.assertEqual(sj.kind(job(title="Site Inspector", place="Cork"), "Public bodies", SETTINGS), "wider")
        self.assertEqual(sj.kind(job(title="Project Manager", place="Cork"), "Public bodies", SETTINGS), "")
        self.assertEqual(sj.kind(job(title="Site Inspector", place="Cork"), "Water", SETTINGS), "")

    def test_a_group_can_drop_words_of_its_own(self):
        self.assertEqual(sj.kind(job(title="River Team Leader"), "Charities", SETTINGS), "")
        self.assertEqual(sj.kind(job(title="River Team Leader"), "Water", SETTINGS), "field")

    def test_the_unit_counts_for_field_words_but_not_for_a_groups_words(self):
        self.assertEqual(sj.kind(job(title="Officer", place="Bonn", unit="Hydrology Branch"), "Charities", SETTINGS), "field")
        self.assertEqual(sj.kind(job(title="Driver", place="Bonn", unit="Programme Adviser Office"), "Charities", SETTINGS), "")

    def test_dropped_words_win(self):
        self.assertEqual(sj.kind(job(title="Hydrology Intern"), "Water", SETTINGS), "")
        self.assertEqual(sj.kind(job(title="International Hydrology Lead"), "Water", SETTINGS), "field")


class Feeds(unittest.TestCase):
    """Each reader turns one site's list into jobs. `pages` maps an address to what the site sends; "*" is for the rest."""

    def read(self, board, address, pages, search=("river",)):
        self.asked, self.headers = [], []

        def fetch(url, body=None, headers=None):
            self.asked.append((url, body))
            self.headers.append(headers)
            reply = pages[url] if url in pages else pages["*"]
            return reply(url, body) if callable(reply) else reply
        return sj.READERS[board](address, fetch, list(search))

    def test_greenhouse(self):
        feed = json.dumps({"jobs": [{"id": 4950000101, "title": "Water Quality Lead", "location": {"name": "Cork"},
                                     "absolute_url": "https://calderbrook.example/jobs/4950000101?gh_jid=4950000101",
                                     "first_published": "2026-08-21T06:28:24-04:00"}]})
        r = self.read("greenhouse", "https://job-boards.greenhouse.io/calderbrook",
                      {"https://boards-api.greenhouse.io/v1/boards/calderbrook/jobs": feed})
        self.assertEqual(r.jobs, [sj.Job("4950000101", "Water Quality Lead", "Cork",
                                         "https://calderbrook.example/jobs/4950000101?gh_jid=4950000101", "2026-08-21")])
        self.assertTrue(r.full)

    def test_greenhouse_in_europe_is_read_at_the_same_address(self):
        self.read("greenhouse", "https://job-boards.eu.greenhouse.io/tarnvalley", {"*": '{"jobs": []}'})
        self.assertEqual(self.asked[0][0], "https://boards-api.greenhouse.io/v1/boards/tarnvalley/jobs")

    def test_lever(self):
        feed = json.dumps([{"id": "db15fc9c-0001", "text": "River Engineer", "createdAt": 1791305879690,
                            "categories": {"location": "Cork", "allLocations": ["Cork", "London"]},
                            "hostedUrl": "https://jobs.lever.co/tarnvalley/db15fc9c-0001"}])
        r = self.read("lever", "https://jobs.lever.co/tarnvalley", {"https://api.lever.co/v0/postings/tarnvalley?mode=json": feed})
        self.assertEqual(r.jobs, [sj.Job("db15fc9c-0001", "River Engineer", "Cork; London", "https://jobs.lever.co/tarnvalley/db15fc9c-0001", "2026-10-06")])
        self.read("lever", "https://jobs.eu.lever.co/tarnvalley", {"*": "[]"})
        self.assertEqual(self.asked[0][0], "https://api.eu.lever.co/v0/postings/tarnvalley?mode=json")

    def test_ashby(self):
        feed = json.dumps({"jobs": [{"id": "cf92f94e", "title": "Senior River Engineer", "location": "Bergen",
                                     "secondaryLocations": [{"location": "Cork"}], "isRemote": True,
                                     "address": {"postalAddress": {"addressCountry": "Norway"}},
                                     "publishedAt": "2026-11-12T17:48:11.477+00:00", "jobUrl": "https://jobs.ashbyhq.com/eastmerelabs/cf92f94e"}]})
        r = self.read("ashby", "https://jobs.ashbyhq.com/eastmerelabs", {"https://api.ashbyhq.com/posting-api/job-board/eastmerelabs": feed})
        self.assertEqual(r.jobs, [sj.Job("cf92f94e", "Senior River Engineer", "Bergen, Norway; Cork; Remote",
                                         "https://jobs.ashbyhq.com/eastmerelabs/cf92f94e", "2026-11-12")])

    def test_workable(self):
        feed = json.dumps({"jobs": [{"title": "River Strategist - Norway", "shortcode": "0BFC4A7000", "telecommuting": False,
                                     "url": "https://apply.workable.com/j/0BFC4A7000", "published_on": "2026-08-25",
                                     "locations": [{"country": "Norway", "city": "Bergen"}]}]})
        r = self.read("workable", "https://apply.workable.com/greywater/", {"https://apply.workable.com/api/v1/widget/accounts/greywater": feed})
        self.assertEqual(r.jobs, [sj.Job("0BFC4A7000", "River Strategist - Norway", "Bergen, Norway",
                                         "https://apply.workable.com/greywater/j/0BFC4A7000/", "2026-08-25")])

    def test_workable_lists_a_job_once_with_all_its_places(self):
        row = {"title": "Programme Manager", "shortcode": "A4AD9D1000", "published_on": "2026-06-03"}
        feed = json.dumps({"jobs": [{**row, "city": "Madrid", "country": "Spain"}, {**row, "city": "Cork", "country": "Ireland"}]})
        r = self.read("workable", "https://apply.workable.com/greywater", {"*": feed})
        self.assertEqual([(j.id, j.place) for j in r.jobs], [("A4AD9D1000", "Madrid, Spain; Cork, Ireland")])

    def test_smartrecruiters_reads_every_page(self):
        def page(url, _):
            start = int(url.rsplit("=", 1)[1])
            rows = [{"id": str(n), "name": "Project Manager", "releasedDate": "2026-12-22T20:04:54.415Z",
                     "location": {"fullLocation": "Bergen, , Norway"}} for n in range(start, min(start + 100, 150))]
            return json.dumps({"totalFound": 150, "content": rows})
        r = self.read("smartrecruiters", "https://careers.smartrecruiters.com/MarlowVale1", {"*": page})
        self.assertEqual(len(r.jobs), 150)
        self.assertEqual(r.jobs[0], sj.Job("0", "Project Manager", "Bergen, Norway", "https://jobs.smartrecruiters.com/MarlowVale1/0", "2026-12-22"))
        self.assertTrue(r.full)

    def test_teamtailor_reads_every_page(self):
        item = ("<item><title>River Manager &amp; Lead</title><pubDate>Mon, 20 Jul 2026 12:56:35 +0100</pubDate>"
                "<link>https://careers.saltmarsh.example/jobs/{n}-river-manager</link><tt:locations><tt:location>"
                "<tt:city>Porto</tt:city><tt:country>Portugal</tt:country></tt:location></tt:locations></item>")

        def page(url, _):
            start = int(url.rsplit("=", 1)[1]) if "offset" in url else 0
            return ('<rss xmlns:tt="https://teamtailor.com/locations"><channel>'
                    + "".join(item.format(n=n) for n in range(start, min(start + 100, 126))) + "</channel></rss>")
        r = self.read("teamtailor", "https://saltmarsh.teamtailor.com", {"*": page})
        self.assertEqual(len(r.jobs), 126)
        self.assertEqual(r.jobs[7], sj.Job("7", "River Manager & Lead", "Porto, Portugal", "https://careers.saltmarsh.example/jobs/7-river-manager", "2026-07-20"))

    def test_recruitee(self):
        feed = json.dumps({"offers": [{"id": 2860000, "title": "Safety Adviser", "city": "Lusaka", "country": "Zambia",
                                       "published_at": "2026-12-14 06:25:01 UTC", "close_at": "2027-01-08 23:59:59 UTC",
                                       "careers_url": "https://saltmarsh.recruitee.com/o/safety-adviser"}]})
        r = self.read("recruitee", "https://saltmarsh.recruitee.com", {"https://saltmarsh.recruitee.com/api/offers/": feed})
        self.assertEqual(r.jobs, [sj.Job("safety-adviser", "Safety Adviser", "Lusaka, Zambia",
                                         "https://saltmarsh.recruitee.com/o/safety-adviser", "2026-12-14", "2027-01-08")])

    def test_workday_searches_and_is_not_a_full_list(self):
        def page(url, body):
            row = {"title": f"Job for {body['searchText']}", "externalPath": f"/job/Cork/{body['searchText']}_JR-1", "locationsText": "Cork"}
            return json.dumps({"jobPostings": [row, {**row, "externalPath": "/job/Cork/Same_JR-9", "title": "Same"}]})
        r = self.read("workday", "https://marlowvale.wd3.myworkdayjobs.com/MV_Careers", {"*": page}, ("flood risk", "safety"))
        self.assertEqual(self.asked[0][0], "https://marlowvale.wd3.myworkdayjobs.com/wday/cxs/marlowvale/MV_Careers/jobs")
        self.assertEqual([j.title for j in r.jobs], ["Job for flood risk", "Same", "Job for safety"])
        self.assertEqual(r.jobs[1].url, "https://marlowvale.wd3.myworkdayjobs.com/MV_Careers/job/Cork/Same_JR-9")
        self.assertFalse(r.full)

    def test_workday_place_comes_from_the_address_when_the_list_does_not_name_it(self):
        rows = [{"title": "River Lead", "externalPath": "/job/US---CO-Denver/River-Lead_R1", "locationsText": "4 Locations"},
                {"title": "River Lead", "externalPath": "/job/Bergen-Norway/River-Lead_R2"},
                {"title": "Mechanic", "externalPath": "/job/US-TX-Waco/Mechanic_R3", "locationsText": "US-TX-Waco"}]
        r = self.read("workday", "https://marlowvale.wd5.myworkdayjobs.com/Search", {"*": json.dumps({"jobPostings": rows})})
        self.assertEqual([j.place for j in r.jobs], ["US CO Denver", "Bergen Norway", "US TX Waco"])

    TILE = ('<li class="job-tile job-id-{n} job-row-index-1" data-url="/job/North-Haven-Project-Manager-%28Trials%29-West/{n}/">'
            '<a class="jobTitle-link" href="/job/x/{n}/"> Project Manager (Trials) &amp; Lead </a></li>')

    def test_successfactors_reads_tiles_until_nothing_new(self):
        def page(url, _):
            start = int(url.rsplit("=", 1)[1])
            return "".join(self.TILE.format(n=1000 + n) for n in range(start, min(start + 25, 40)))
        r = self.read("successfactors", "https://careers.calderbrook.example", {"*": page})
        self.assertEqual(len(r.jobs), 40)
        self.assertEqual(r.jobs[0], sj.Job("1000", "Project Manager (Trials) & Lead", "North Haven",
                                           "https://careers.calderbrook.example/job/North-Haven-Project-Manager-%28Trials%29-West/1000/"))
        self.assertTrue(r.full)

    def test_successfactors_tile_with_a_place_and_a_date_of_its_own(self):
        tile = ('<li class="job-tile job-id-600000317 x" data-url="/job/Various-River-Technician/600000317/">'
                '<a class="jobTitle-link" href="/job/Various-River-Technician/600000317/"> River Technician </a>'
                '<div id="job-600000317-desktop-section-date-value">Jan 1, 2027</div>'
                '<div id="job-600000317-desktop-section-location-value">Various, TX</div></li>')
        r = self.read("successfactors", "https://jobs.calderbrook.example", {"*": tile})
        self.assertEqual(r.jobs, [sj.Job("600000317", "River Technician", "Various, TX",
                                         "https://jobs.calderbrook.example/job/Various-River-Technician/600000317/", "2027-01-01")])

    def test_successfactors_place_when_the_address_drops_a_sign_or_ends_in_a_state(self):
        tile = '<li class="job-tile job-id-{0} x" data-url="/job/{1}/{0}/"><a class="jobTitle-link" href="x">{2}</a></li>'
        rows = (("Dublin-EngineerAnalyst-Floods-Lein", "Engineer/Analyst - Floods"), ("Waco-Junior-Technician-TX-76701", "Junior Technician"),
                ("DENVER-Inspector-3-CO-80014", "Inspector 3"), ("Porthaven-Assistant-PH20-8JG", "Assistant"))
        r = self.read("successfactors", "https://x.example", {"*": "".join(tile.format(n, *row) for n, row in enumerate(rows, 1001))})
        self.assertEqual([j.place for j in r.jobs], ["Dublin", "Waco, TX", "DENVER, CO", "Porthaven"])

    def test_successfactors_without_tiles_searches_its_feed(self):
        feed = ("<rss><channel><item><title><![CDATA[River Specialist (Waco, TX, US)]]></title>"
                "<pubDate>Wed, 30 Dec 2026 2:00:00 GMT</pubDate><link>https://jobs.saltmarsh.example/job/Waco-River/733000122/"
                "?feedId=null&amp;utm_source=J2WRSS</link></item></channel></rss>")
        r = self.read("successfactors", "https://jobs.saltmarsh.example",
                      {"https://jobs.saltmarsh.example/tile-search-results/?startrow=0": "<div>none</div>", "*": feed}, ("river", "safety"))
        self.assertEqual(r.jobs, [sj.Job("733000122", "River Specialist", "Waco, TX, US", "https://jobs.saltmarsh.example/job/Waco-River/733000122/", "2026-12-30")])
        self.assertFalse(r.full)

    def test_kula(self):
        feed = ('<rss xmlns:job="https://kula.ai/rss"><channel><item><title>River Specialist</title>'
                "<link>https://careers.kula.ai/calderbrook/71000/apply</link><pubDate>Tue, 17 Nov 2026 17:12:06 +0000</pubDate>"
                "<job:location><job:officeName>Cork</job:officeName><job:country>Ireland</job:country></job:location></item></channel></rss>")
        r = self.read("kula", "https://careers.kula.ai/calderbrook", {"https://careers.kula.ai/calderbrook/feed": feed})
        self.assertEqual(r.jobs, [sj.Job("71000", "River Specialist", "Cork, Ireland", "https://careers.kula.ai/calderbrook/71000", "2026-11-17")])

    def test_emply_shows_a_few_jobs_and_is_asked_for_the_rest(self):
        def row(n):
            return {"title": f"G{n}: Investigator", "titleAsUrl": "investigator", "shortId": f"s{n}", "location": "Aarhus, Denmark",
                    "published": "2026-12-21T13:13:47.4Z", "deadline": "2027-01-17T22:59:00Z" if n else None}
        page = ("<script>proceedBatch({ vacancies : JSON.parse('" + json.dumps([row(0), row(1)]).replace('"', '\\"') + "') , count : 5});"
                "var config = { count: 2, sectionId: '1d29ac5a-0000', langCode: languageKey };</script>")

        def rest(_, body):
            return json.dumps({"vacancies": [row(n) for n in range(body["offset"], min(body["offset"] + 2, 5))], "count": 5})
        r = self.read("emply", "https://greywater.career.emply.com", {"https://greywater.career.emply.com/": page, "*": rest})
        self.assertEqual([body["sectionId"] for _, body in self.asked if body], ["1d29ac5a-0000"] * 2)
        self.assertEqual([j.id for j in r.jobs], ["s0", "s1", "s2", "s3", "s4"])
        self.assertEqual(r.jobs[1], sj.Job("s1", "G1: Investigator", "Aarhus, Denmark",
                                           "https://greywater.career.emply.com/ad/investigator/s1", "2026-12-21", "2027-01-17"))
        self.assertEqual(r.jobs[0].closes, "")
        self.assertTrue(r.full)

    def test_un_careers_reads_every_page(self):
        def page(_, body):
            start = body["pagination"]["page"] * 100
            rows = [{"jobId": n, "postingTitle": "HYDROLOGIST, P3", "dutyStation": [{"description": "NAIROBI"}],
                     "startDate": "2026-12-31T05:00:00.000Z", "endDate": "2027-01-15T04:59:59.000Z",
                     "dept": {"name": "Department of Rivers"}} for n in range(start, min(start + 100, 130))]
            return json.dumps({"data": {"list": rows, "count": 130}})
        r = self.read("un", "https://careers.un.org", {"*": page})
        self.assertEqual(len(r.jobs), 130)
        self.assertEqual(r.jobs[1], sj.Job("1", "HYDROLOGIST, P3", "NAIROBI", "https://careers.un.org/jobSearchDescription/1?language=en",
                                           "2026-12-31", "2027-01-14", "Department of Rivers"))

    def test_reliefweb_searches(self):
        feed = ("<rss><channel><item><title>Water Manager - Chad</title><link>https://reliefweb.int/job/4240001/water"
                "</link><pubDate>Tue, 22 Dec 2026 09:48:38 +0000</pubDate><description>&lt;div class=\"tag country\"&gt;Country: "
                "Chad&lt;/div&gt; &lt;div class=\"tag source\"&gt;Organization: Clean Rivers Trust&lt;/div&gt; &lt;div "
                "class=\"date closing\"&gt;Closing date: 9 Jan 2027&lt;/div&gt;</description></item></channel></rss>")
        r = self.read("reliefweb", "https://reliefweb.int", {"*": feed}, ('"water quality"', "WASH"))
        self.assertEqual(self.asked[0][0], "https://reliefweb.int/jobs/rss.xml?search=%22water%20quality%22")
        self.assertEqual(r.jobs, [sj.Job("4240001", "Water Manager - Chad", "Chad", "https://reliefweb.int/job/4240001/water",
                                         "2026-12-22", "2027-01-09", "Clean Rivers Trust")])
        self.assertFalse(r.full)

    def test_oracle_reads_every_page(self):
        address = "https://fa-abcd.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1"

        def page(url, _):
            start = int(url.split("offset=")[1].split(",")[0])
            rows = [{"Id": str(n), "Title": "Director, Safety", "PostedDate": "2026-12-20", "PostingEndDate": "2027-01-08",
                     "PrimaryLocation": "Bergen, Norway"} for n in range(start, min(start + 100, 117))]
            return json.dumps({"items": [{"TotalJobsCount": 117, "requisitionList": rows}]})
        r = self.read("oracle", address + "/jobs", {"*": page})
        self.assertEqual(len(r.jobs), 117)
        self.assertEqual(r.jobs[0], sj.Job("0", "Director, Safety", "Bergen, Norway", address + "/job/0", "2026-12-20", "2027-01-07"))

    def test_phenom(self):
        feed = json.dumps({"refineSearch": {"totalHits": 1, "data": {"jobs": [
            {"jobId": "20900", "title": "Safety Manager", "location": "Cork, Ireland", "postedDate": "2026-11-23T07:05:00.000+0000"}]}}})
        r = self.read("phenom", "https://careers.greywater.example", {"https://careers.greywater.example/widgets": feed})
        self.assertEqual(r.jobs, [sj.Job("20900", "Safety Manager", "Cork, Ireland", "https://careers.greywater.example/global/en/job/20900/", "2026-11-23")])
        self.assertTrue(r.full)

    def test_taleo(self):
        def page(url, body):
            if body is None:
                return '<a href="x?portal=8100000373">'
            return json.dumps({"pagingData": {"totalCount": 1}, "requisitionList": [] if body["pageNo"] > 1 else [
                {"jobId": "1390001", "contestNo": "2026/0500 (000994)",
                 "column": ["River Inspector(P4)", '["Denmark-Aarhus-Head Office"]', "2027-01-12, 11:59:00 PM"]}]})
        r = self.read("taleo", "https://saltmarsh.taleo.net/careersection/ex/jobsearch.ftl", {"*": page})
        self.assertIn("portal=8100000373", self.asked[1][0])
        self.assertEqual([f["id"] for f in self.asked[1][1]["filterSelectionParam"]["searchFilterSelections"]], ["POSTING_DATE", "LOCATION", "JOB_FIELD"])
        self.assertEqual(self.headers[1], {"tz": "GMT+01:00"})                                              # the site fails without it
        self.assertEqual(r.jobs, [sj.Job("1390001", "River Inspector(P4)", "Denmark-Aarhus-Head Office",
                                         "https://saltmarsh.taleo.net/careersection/ex/jobdetail.ftl?job=1390001", "", "2027-01-12")])

    def test_stops_when_a_site_keeps_sending_the_same_page(self):
        def taleo(url, body):
            return '<a href="x?portal=1">' if body is None else json.dumps({"pagingData": {"totalCount": 10}, "requisitionList": [
                {"jobId": "1390001", "column": ["Inspector", '["Aarhus"]']}]})
        r = self.read("taleo", "https://saltmarsh.taleo.net/careersection/ex/jobsearch.ftl", {"*": taleo})
        self.assertEqual((len(r.jobs), r.full, len(self.asked)), (1, True, 3))
        feed = "<rss><channel>" + "".join(f"<item><title>A</title><link>https://x/jobs/{n}</link></item>" for n in range(100)) + "</channel></rss>"
        r = self.read("teamtailor", "https://x.teamtailor.com", {"*": feed})
        self.assertEqual((len(r.jobs), r.full, len(self.asked)), (100, True, 2))

    def test_collage(self):
        page = ('<ul><li><a class="clearfix table" href="https://secure.collage.co/jobs/greywater/63000"><div><div class='
                '"ATS-position-title">Manager of Health, Safety, and Rivers</div></div><span class="jumbo '
                'ATS-commitment-and-location">Full Time<span class="mx1 ATS-bullet-point"></span>Cork, IE</span></a></li></ul>')
        r = self.read("collage", "https://secure.collage.co/jobs/greywater", {"https://secure.collage.co/jobs/greywater": page})
        self.assertEqual(r.jobs, [sj.Job("63000", "Manager of Health, Safety, and Rivers", "Cork, IE", "https://secure.collage.co/jobs/greywater/63000")])

    def test_titles_are_cleaned(self):
        self.assertEqual(sj.clean(" Lead [x](http://bad) |  `GIS`\n&amp; data \u200b" + "a" * 300)[:31], "Lead (x)(http://bad) / 'GIS' & ")
        self.assertLessEqual(len(sj.clean("a" * 300)), 140)

    def test_a_list_that_is_not_what_we_expect_is_an_error_not_an_empty_list(self):
        for board, address, reply in (("greenhouse", "https://job-boards.greenhouse.io/x", '{"error": "gone"}'),
                                      ("emply", "https://x.career.emply.com", "<html>Maintenance</html>"),
                                      ("collage", "https://secure.collage.co/jobs/x", "<html>Maintenance</html>"),
                                      ("taleo", "https://x.taleo.net/careersection/ex/jobsearch.ftl", "<html></html>")):
            with self.subTest(board), self.assertRaises(Exception):
                self.read(board, address, {"*": reply})


LEADS = """# Job leads

21. [ ] **River Specialist, Calderbrook Water**, Cork. No closing date seen. [Advert](https://careers.kula.ai/calderbrook/71000-river-specialist)
    - In preparation. More at [their page](https://calderbrook.example/careers)
14. [ ] **Director, Safety, Saltmarsh Agency**, Bergen. **Closes 8 January 2027, 11:59 pm Oslo time.** [Advert](https://careers.saltmarsh.example/en/sites/CX_1/job/102000)
7. [x] **Training Analyst, Marlow Vale**, Cork. **Closes 7 January 2027.** [Advert](https://jobs.marlowvale.example/job/Cork-Health-&-Safety-%28HSE%29-Analyst/608000717/)
- [ ] **River Officer** (closes 29 December 2026) and **Field Trials** (closes 5 February 2027), Greywater. [Officer](https://careers.greywater.example/job/Officer/733000722/), [Trials](https://careers.greywater.example/job/Trials/733000922/)

## Closed

- **Lake Office**, Aarhus ([rules](https://lake.example/rules))
"""
TODAY = "2027-01-10"
FIRM = sj.Employer("Calderbrook Water", "Water", "kula", "https://careers.kula.ai/calderbrook")


class Memory(unittest.TestCase):
    """What the scan remembers between readings."""

    def setUp(self):
        self.state = sj.empty_state()

    def take(self, jobs, today, full=True):
        sj.take_in(self.state, FIRM, sj.Listing(jobs, full), SETTINGS, today)

    def test_keeps_only_jobs_that_match(self):
        self.take([job(), job(title="Accountant", url="https://x.example/jobs/2")], "2027-01-01")
        self.assertEqual(list(self.state["jobs"]), ["https://x.example/jobs/1"])
        self.assertEqual(self.state["lists"]["Calderbrook Water"]["open"], 2)

    def test_jobs_in_an_employers_first_reading_are_not_new(self):
        self.take([job()], "2027-01-01")
        self.assertFalse(sj.is_new(self.state, "https://x.example/jobs/1", "2027-01-01"))

    def test_a_job_that_appears_later_is_new_for_a_week(self):
        self.take([], "2027-01-01")
        self.take([job()], "2027-01-10")
        self.assertEqual([sj.is_new(self.state, "https://x.example/jobs/1", d) for d in ("2027-01-10", "2027-01-16", "2027-01-17")], [True, True, False])

    def test_first_seen_is_kept_and_the_rest_is_refreshed(self):
        self.take([job()], "2027-01-01")
        self.take([job(title="Hydrology Manager")], "2027-01-08")
        seen = self.state["jobs"]["https://x.example/jobs/1"]
        self.assertEqual((seen["first_seen"], seen["last_seen"], seen["title"]), ("2027-01-01", "2027-01-08", "Hydrology Manager"))

    def test_a_job_missing_from_the_last_reading_is_not_open(self):
        self.take([job()], "2027-01-01")
        self.take([], "2027-01-08")
        self.assertEqual(sj.still_open(self.state), {})

    def test_a_job_that_no_longer_matches_is_not_shown(self):
        self.take([job()], "2027-01-01")
        self.take([job(title="Accountant")], "2027-01-08")
        self.assertEqual(sj.still_open(self.state), {})

    def test_left_out_survives_the_next_reading(self):
        self.take([job()], "2027-01-01")
        sj.leave_out(self.state, "https://x.example/jobs/1", "too far away")
        self.take([job()], "2027-01-08")
        self.assertEqual(self.state["jobs"]["https://x.example/jobs/1"]["left_out"], "too far away")
        self.assertEqual(sj.still_open(self.state), {})


class Leads(unittest.TestCase):
    def setUp(self):
        self.leads = sj.read_leads(LEADS)
        self.first = self.leads[0].links[0]

    def test_one_lead_per_checkbox_with_its_links_and_dates(self):
        self.assertEqual([(l.name, l.sent, l.closes) for l in self.leads], [
            ("River Specialist, Calderbrook Water", False, []),
            ("Director, Safety, Saltmarsh Agency", False, ["2027-01-08"]),
            ("Training Analyst, Marlow Vale", True, ["2027-01-07"]),
            ("River Officer", False, ["2026-12-29", "2027-02-05"])])
        self.assertEqual(self.first, "https://careers.kula.ai/calderbrook/71000-river-specialist")
        self.assertEqual(self.leads[2].links, ["https://jobs.marlowvale.example/job/Cork-Health-&-Safety-%28HSE%29-Analyst/608000717/"])
        self.assertEqual(len(self.leads[3].links), 2)

    def on(self, link, address, jobs, full=True, also=""):
        return sj.on_list(link, sj.Employer("X", "", "kula", address, also), sj.Listing(jobs, full))

    def test_lead_found_on_the_employers_list(self):
        self.assertIs(self.on(self.first, FIRM.address, [job(id="71000", url=FIRM.address + "/71000")]), True)

    def test_a_short_number_counts_only_on_the_employers_own_site(self):
        self.assertIsNone(self.on("https://far.example/job/1", FIRM.address, [job(id="1", url=FIRM.address + "/1")]))

    def test_a_long_number_is_enough_when_the_link_has_no_name(self):
        jobs = [job(id="0BFC4A7000", url="https://apply.workable.com/greywater/j/0BFC4A7000/")]
        self.assertIs(self.on("https://apply.workable.com/j/0BFC4A7000", "https://apply.workable.com/greywater", jobs), True)

    def test_lead_missing_from_a_full_list_has_gone(self):
        self.assertIs(self.on(self.first, FIRM.address, [job(id="1", url=FIRM.address + "/1")]), False)

    def test_lead_missing_from_a_part_list_or_another_employers_list_is_unknown(self):
        self.assertIsNone(self.on(self.first, FIRM.address, [], full=False))
        self.assertIsNone(self.on(self.first, "https://careers.kula.ai/other", []))

    def test_a_list_can_have_a_second_public_address(self):
        link, address = self.leads[1].links[0], "https://fa-abcd.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs"
        self.assertIsNone(self.on(link, address, []))
        self.assertIs(self.on(link, address, [], also="https://careers.saltmarsh.example"), False)

    def test_page_check(self):
        def page(reply):
            def fetch(url, body=None):
                if isinstance(reply, Exception):
                    raise reply
                return reply
            return sj.page_state("https://x.example/1", fetch)
        self.assertEqual(page("<h1>Director</h1> Apply now"), "opens")
        self.assertEqual(page("<p>This job is no\n longer available.</p>"), "says closed")
        self.assertEqual(page(sj.Gone("404")), "gone")
        self.assertEqual(page(sj.Refused("403")), "not read")
        self.assertEqual(page(TimeoutError()), "not read")


class Report(unittest.TestCase):
    def setUp(self):
        self.state, self.leads = sj.empty_state(), sj.read_leads(LEADS)
        self.take([job(title="Hydrology Lead", id="5", url=FIRM.address + "/5", posted="2026-12-22")], "2027-01-03")

    def take(self, jobs, today):
        sj.take_in(self.state, FIRM, sj.Listing(jobs, True), SETTINGS, today)

    def report(self, settings=SETTINGS, firms=(FIRM,), today=TODAY):
        return sj.report(self.state, self.leads, list(firms), settings, today)

    def section(self, title):
        text = self.report()
        self.assertIn(f"\n## {title}", text)
        return text.split(f"\n## {title}", 1)[1].split("\n## ", 1)[0]

    def test_open_jobs_are_listed_by_country_with_their_link(self):
        part = self.section("In your field, not judged yet")
        self.assertIn("### Norway (1)", part)
        self.assertIn("- **Hydrology Lead**, Calderbrook Water. Bergen, NO. Posted 22 December 2026. [Advert](https://careers.kula.ai/calderbrook/5)", part)

    def test_the_unit_is_shown(self):
        self.take([job(id="9", url=FIRM.address + "/9", unit="Rivers Branch")], TODAY)
        self.assertIn("- **Hydrologist**, Calderbrook Water, Rivers Branch. Bergen, NO.", self.report())

    def test_new_jobs_come_first_and_only_once(self):
        old = job(title="Hydrology Lead", id="5", url=FIRM.address + "/5")
        self.take([old, job(title="River Adviser", id="6", url=FIRM.address + "/6", closes="2027-01-20")], TODAY)
        text = self.report()
        self.assertLess(text.index("## New"), text.index("## Saved leads"))
        self.assertIn("River Adviser", self.section("New"))
        self.assertIn("Closes 20 January 2027.", self.section("New"))
        self.assertEqual(text.count("River Adviser"), 1)

    def test_a_job_already_saved_as_a_lead_is_not_shown_again(self):
        self.take([job(title="River Specialist II", id="71000", url=FIRM.address + "/71000")], TODAY)
        self.assertNotIn("River Specialist II", self.report())

    def test_an_area_can_be_counted_and_not_listed(self):
        self.take([job(title="River Lead", id="7", url=FIRM.address + "/7", place="Austin, TX"), job(id="8", url=FIRM.address + "/8", place="London")], TODAY)
        text = self.report({**SETTINGS, "count_only": ["United States", "United Kingdom"]})
        self.assertNotIn("River Lead", text)
        self.assertIn("## Counted, not listed\n\n- United States: 1\n- United Kingdom: 1\n", text)

    def test_new_settings_apply_to_jobs_already_known(self):
        self.assertNotIn("Hydrology Lead", self.report({**SETTINGS, "drop": ["hydrology lead"]}))

    def test_jobs_of_an_employer_taken_off_the_list_are_not_shown(self):
        self.assertNotIn("Hydrology Lead", self.report(firms=()))

    def test_broader_titles_have_their_own_sections(self):
        self.take([job(title="Safety Adviser", id="8", url=FIRM.address + "/8", place="Cork")], TODAY)
        self.assertNotIn("Safety Adviser", self.section("New in your field"))
        self.assertIn("Safety Adviser", self.section("New, broader titles"))
        self.state["jobs"][FIRM.address + "/8"]["first_seen"] = "2027-01-03"
        self.assertIn("Safety Adviser", self.section("Broader titles"))

    def test_leads_to_look_at(self):
        self.state["leads"] = {self.leads[0].links[0]: {"state": "gone", "checked": TODAY}, self.leads[3].links[0]: {"state": "says closed", "checked": TODAY},
                               self.leads[3].links[1]: {"state": "opens", "checked": TODAY}}
        part = self.section("Saved leads to look at")
        self.assertIn("**River Specialist, Calderbrook Water**: no longer on the employer's list or its page has gone.", part)
        self.assertIn("**Director, Safety, Saltmarsh Agency**: closed on 8 January 2027.", part)
        self.assertIn("**River Officer**: its page says it may have closed.", part)

    def test_sent_applications_are_left_alone_when_the_date_passes(self):
        self.assertNotIn("Training Analyst", self.section("Saved leads to look at"))

    def test_a_lead_that_closes_within_two_weeks_is_named(self):
        self.assertIn("**Director, Safety, Saltmarsh Agency**: closes on 8 January 2027.", self.report(today="2027-01-01"))

    def test_lists_that_failed_are_named(self):
        sj.failed(self.state, FIRM, "refused (429)", TODAY, refused=True)
        self.assertIn("Calderbrook Water: refused (429)", self.section("Lists that could not be read"))


class FakeWeb:
    """Stands in for the internet: one feed per employer, or an error."""

    def __init__(self, replies, limit=999):
        self.replies, self.limit, self.asked = replies, limit, []

    def fetch(self, url, body=None):
        self.asked.append(url)
        reply = self.replies.get(url, sj.Gone("404"))
        if isinstance(reply, Exception):
            raise reply
        return reply

    def out_of_time(self):
        return len(self.asked) >= self.limit


def kula_feed(name, *titles):
    rows = "".join(f"<item><title>{t}</title><link>https://careers.kula.ai/{name}/{n}/apply</link></item>" for n, t in enumerate(titles, 1))
    return f"<rss><channel>{rows}</channel></rss>"


class Scan(VaultCase):
    ONE, TWO = "https://careers.kula.ai/one/feed", "https://careers.kula.ai/two/feed"

    def setUp(self):
        super().setUp()
        self.put("_system/scan/settings.yaml", notes.yaml.safe_dump(SETTINGS, allow_unicode=True))
        self.put("_system/scan/employers.csv", "employer,group,board,address,also,search\nOne,Water,kula,https://careers.kula.ai/one,,\n"
                                               "Two,Water,kula,https://careers.kula.ai/two,,\n")
        self.put("Job leads.md", "1. [ ] **Old Lead, One**. [Advert](https://careers.kula.ai/one/99)\n"
                                 "2. [ ] **Far Lead, Elsewhere**. [Advert](https://far.example/job/1)\n")
        self.pages = {self.ONE: kula_feed("one", "River Lead", "Cook"), self.TWO: kula_feed("two", "GIS Adviser"), "https://far.example/job/1": "Apply now"}

    def scan(self, web, today="2027-01-01", only=()):
        return sj.scan(self.root, web, today, only, workers=1)

    def text(self):
        return (self.root / "Job scan.md").read_text(encoding="utf-8")

    def state(self):
        return json.loads((self.root / "_system/state/job-scan.json").read_text(encoding="utf-8"))

    def change(self, rel, old, new):
        path = self.root / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def test_reads_every_list_checks_leads_and_writes_the_note(self):
        said = self.scan(FakeWeb(self.pages))
        self.assertIn("River Lead", self.text())
        self.assertIn("GIS Adviser", self.text())
        self.assertIn("**Old Lead, One**: no longer on the employer's list", self.text())
        self.assertEqual(self.state()["leads"]["https://far.example/job/1"]["state"], "opens")
        self.assertIn("All 2 lists read", said)

    def test_a_job_with_an_application_folder_is_not_shown(self):
        self.put("applications/2027-01 Two - GIS Adviser/Advert.md", "Open on 1 January 2027: https://careers.kula.ai/two/1/\n")
        self.scan(FakeWeb(self.pages))
        self.assertNotIn("GIS Adviser", self.text())
        self.assertIn("River Lead", self.text())

    def test_goes_on_where_it_stopped(self):
        self.assertIn("1 of 2 lists still to read", self.scan(FakeWeb(self.pages, limit=1)))
        web = FakeWeb(self.pages)
        self.scan(web)
        self.assertEqual(web.asked, [self.TWO, "https://far.example/job/1"])

    def test_a_second_scan_the_same_day_reads_nothing_again(self):
        self.scan(FakeWeb(self.pages))
        web = FakeWeb(self.pages)
        self.scan(web)
        self.assertEqual(web.asked, [])

    def test_only_reads_the_named_employer_again(self):
        self.scan(FakeWeb(self.pages))
        web = FakeWeb(self.pages)
        self.scan(web, only=["two"])
        self.assertEqual(web.asked, [self.TWO])

    def test_an_unknown_name_is_an_error(self):
        with self.assertRaises(SystemExit):
            self.scan(FakeWeb(self.pages), only=["Three"])

    def test_a_site_that_refuses_is_left_alone_until_the_next_day(self):
        pages = {**self.pages, self.TWO: sj.Refused("429")}
        self.assertIn("could not read: Two", self.scan(FakeWeb(pages)))
        web = FakeWeb(pages)
        self.scan(web)
        self.assertEqual(web.asked, [])
        self.scan(web, today="2027-01-02")
        self.assertIn(self.TWO, web.asked)

    def test_another_kind_of_failure_is_tried_twice_a_day(self):
        counts = []
        for _ in range(3):
            web = FakeWeb({**self.pages, self.TWO: TimeoutError("timed out")})
            self.scan(web)
            counts.append(web.asked.count(self.TWO))
        self.assertEqual(counts, [1, 1, 0])

    def test_failure_keeps_what_was_known(self):
        self.scan(FakeWeb(self.pages))
        self.scan(FakeWeb({**self.pages, self.TWO: TimeoutError()}), today="2027-01-02")
        self.assertIn("GIS Adviser", self.text())

    def test_a_word_that_yaml_reads_as_yes_or_no_is_an_error(self):
        self.change("_system/scan/settings.yaml", "'NO'", "NO")
        with self.assertRaisesRegex(SystemExit, "quotes"):
            self.scan(FakeWeb(self.pages))

    def test_a_kind_of_site_it_cannot_read_is_an_error(self):
        self.change("_system/scan/employers.csv", "Two,Water,kula", "Two,Water,pinpoint")
        with self.assertRaisesRegex(SystemExit, "no reader for Two .pinpoint..*greenhouse"):
            self.scan(FakeWeb(self.pages))

    def test_a_site_that_has_to_be_asked_for_words_says_so_when_there_are_none(self):
        self.change("_system/scan/employers.csv", "Two,Water,kula,https://careers.kula.ai/two", "Two,Water,workday,https://two.wd3.myworkdayjobs.com/Careers")
        self.change("_system/scan/settings.yaml", "search:\n- river\n- safety\n", "search: []\n")
        self.scan(FakeWeb(self.pages))
        self.assertIn("- Two: this kind of site has to be asked for words", self.text())

    def test_never_writes_over_a_note_it_did_not_make(self):
        self.put("Job scan.md", "# My own note\n")
        with self.assertRaises(SystemExit):
            self.scan(FakeWeb(self.pages))
        self.assertEqual(self.text(), "# My own note\n")

    def command(self, *args):
        done = subprocess.run([sys.executable, str(self.root / "_system/scripts/scan_jobs.py"), *args], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        return done.returncode, done.stdout + done.stderr

    def test_leaving_jobs_out_from_the_command_line(self):
        self.scan(FakeWeb(self.pages))
        self.assertEqual(self.command("drop", "too far", "https://careers.kula.ai/one/1"), (0, "Left out: 1.\n"))
        self.assertNotIn("River Lead", self.text())
        code, said = self.command("drop", "too far", "https://careers.kula.ai/one/77")
        self.assertEqual(code, 1)
        self.assertIn("STOPPED: not in the last scan", said)


class FirstTime(VaultCase):
    """A vault whose scan was never set up says what to do."""

    def test_no_employers(self):
        with self.assertRaisesRegex(SystemExit, "No employers yet.*employers.csv"):
            sj.scan(self.root, FakeWeb({}), TODAY)

    def test_no_words(self):
        self.put("_system/scan/employers.csv", "employer,group,board,address,also,search\nOne,Water,kula,https://careers.kula.ai/one,,\n")
        with self.assertRaisesRegex(SystemExit, "No words to look for yet"):
            sj.scan(self.root, FakeWeb({}), TODAY)


class Reply(io.BytesIO):
    def __init__(self, text=b"ok", url="https://a.example/1", headers=None):
        super().__init__(text)
        self.url, self.headers = url, headers or {}

    def geturl(self):
        return self.url


class Manners(unittest.TestCase):
    """How the scan behaves towards the sites it reads. The clock and the connection are stand-ins."""

    def setUp(self):
        self.now, self.opened = 0.0, []

    def web(self, seconds=100, reply=None):
        def sleep(s):
            self.now += s

        def opener(request, timeout):
            self.opened.append((request, self.now, timeout))
            if isinstance(reply, Exception):
                raise reply
            return reply or Reply()
        return sj.Web(seconds, {"default": 0.5, "slow.example": 3}, opener=opener, clock=lambda: self.now, sleep=sleep)

    def test_waits_between_two_pages_of_the_same_site(self):
        web = self.web()
        for url in ("https://a.example/1", "https://a.example/2", "https://b.example/1", "https://slow.example/1", "https://slow.example/2"):
            web.fetch(url)
        self.assertEqual([t for _, t, _ in self.opened], [0.0, 0.5, 0.5, 0.5, 3.5])

    def test_says_who_it_is_and_sends_a_body_as_json(self):
        self.web().fetch("https://a.example/1", {"q": "river"}, {"tz": "GMT+01:00"})
        request = self.opened[0][0]
        self.assertEqual(request.get_header("Tz"), "GMT+01:00")
        self.assertIn("personal job search", request.get_header("User-agent"))
        self.assertEqual(json.loads(request.data), {"q": "river"})

    def error(self, code):
        return urllib.error.HTTPError("https://a.example/1", code, "no", {}, None)

    def test_stops_at_a_site_that_refuses(self):
        for code in (401, 403, 429):
            with self.subTest(code):
                self.opened = []
                web = self.web(reply=self.error(code))
                for _ in range(2):
                    with self.assertRaises(sj.Refused):
                        web.fetch("https://a.example/1")
                self.assertEqual(len(self.opened), 1)

    def test_a_missing_page_is_gone(self):
        for code in (404, 410):
            with self.subTest(code), self.assertRaises(sj.Gone):
                self.web(reply=self.error(code)).fetch("https://a.example/1")

    def test_stops_when_the_time_is_up(self):
        web = self.web(seconds=10)
        self.now = 9
        self.assertFalse(web.out_of_time())
        self.now = 10
        self.assertTrue(web.out_of_time())
        web.fetch("https://a.example/1")                       # a list already begun may go on a little longer
        self.assertLessEqual(self.opened[0][2], 10)
        self.now = 20
        with self.assertRaises(sj.OutOfTime):
            web.fetch("https://a.example/2")

    def test_reads_packed_replies(self):
        reply = Reply(gzip.compress("é".encode()), headers={"Content-Encoding": "gzip"})
        self.assertEqual(self.web(reply=reply).fetch("https://a.example/1"), "é")

    def test_only_secure_addresses(self):
        with self.assertRaises(ValueError):
            self.web().fetch("http://a.example/1")
        with self.assertRaises(ValueError):
            self.web(reply=Reply(url="http://a.example/login")).fetch("https://a.example/1")


if __name__ == "__main__":
    unittest.main()
