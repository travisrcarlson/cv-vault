"""vault_check.py: the folder, the notes, evidence, dates, doubles and views."""
import subprocess
import sys
import unittest
from datetime import date, timedelta

from helpers import VaultCase, notes
import vault_check

BASE = """filters: 'note.type == "qualification"'
formulas:
  days_left: 'if(expires, (date(expires) - today()).days, "")'
views:
  - type: table
    name: All
    groupBy:
      property: kind
      direction: ASC
    order:
      - file.name
      - note.issuer
      - formula.days_left
    sort:
      - property: awarded
        direction: DESC
"""


class Folder(VaultCase):
    def test_a_new_vault_passes_every_check(self):
        for name, check in vault_check.CHECKS.items():
            with self.subTest(name):
                self.assertEqual(check(self.root), [])

    def test_missing_folder_and_file_are_reported_and_folders_can_be_made(self):
        (self.root / "raw/inbox").rmdir()
        (self.root / "log.md").unlink()
        self.assertEqual(vault_check.check_structure(self.root), ["missing folder: raw/inbox", "missing file: log.md"])
        self.assertEqual(vault_check.check_structure(self.root, make=True), ["missing file: log.md"])
        self.assertTrue((self.root / "raw/inbox").is_dir())

    def test_settings_that_no_script_knows(self):
        self.put("_system/settings.yaml", "name:\npage: A5\ncontact: [email, fax]\n")
        found = vault_check.check_settings(self.root)
        self.assertEqual(len(found), 3)
        self.assertIn("name is empty", found[0])
        self.assertIn("'A5', not A4 or Letter", found[1])
        self.assertIn("'fax' is not one of", found[2])

    def test_second_copies_of_sync_services(self):
        for name in ("Python.md", "Python-DESKTOP-4F2K.md", "Train-the-Trainer.md", "Excel (Robin's conflicted copy 2027-01-02).md",
                     "Linux.sync-conflict-20270102-101112-ABCDEFG.md"):
            self.put(f"wiki/skills/{name}")
        self.assertEqual([p.rsplit("/", 1)[1] for p in vault_check.check_conflict_copies(self.root)],
                         ["Excel (Robin's conflicted copy 2027-01-02).md", "Linux.sync-conflict-20270102-101112-ABCDEFG.md", "Python-DESKTOP-4F2K.md"])

    def test_a_paper_named_like_a_copy_in_raw_is_left_alone(self):
        self.put("raw/certificates/Course.pdf")
        self.put("raw/certificates/Course-2023.pdf")
        self.assertEqual(vault_check.check_conflict_copies(self.root), [])


class CommandLine(VaultCase):
    def run_it(self, *args):
        done = subprocess.run([sys.executable, str(self.root / "_system/scripts/vault_check.py"), *args], capture_output=True, text=True, encoding="utf-8")
        return done.returncode, done.stdout + done.stderr

    def test_a_certificate_that_runs_out_is_news_and_not_a_failure(self):
        self.put("raw/certificates/First Aid at Work.pdf")
        self.qualification(status="verified", expires="2020-01-31")
        code, said = self.run_it("notes", "evidence", "expiry")
        self.assertEqual((code, said), (0, "notes OK\nevidence OK\nexpiry: (tell the owner)\n  expired 2020-01-31: Eastmere First Aid - First Aid at Work\n"))
        self.assertEqual(self.run_it("index")[0], 1)

    def test_a_name_that_is_no_check(self):
        code, said = self.run_it("conflict")
        self.assertEqual(code, 2)
        self.assertIn("no such check: conflict. Checks: structure,", said)

    def test_running_it_leaves_nothing_behind(self):
        self.run_it("lint")
        self.assertEqual(list(self.root.rglob("__pycache__")), [])


class Evidence(VaultCase):
    def setUp(self):
        super().setUp()
        for rel in ("certificates/First Aid at Work.pdf", "cvs/CV 2023.docx", "records/Offer letter.pdf"):
            self.put(f"raw/{rel}")

    def found(self):
        return vault_check.check_evidence(self.root)

    def test_a_certificate_verifies(self):
        self.qualification(status="verified")
        self.assertEqual(self.found(), [])

    def test_a_cv_alone_does_not_verify(self):
        self.role(status="verified")
        self.assertEqual(self.found(), ["Calderbrook Water - Water Quality Scientist: verified, but its best evidence has rank 4"])

    def test_one_good_paper_among_weaker_ones_is_enough(self):
        self.role(status="verified", evidence=["[[raw/cvs/CV 2023.docx]]", "[[raw/records/Offer letter.pdf]]"])
        self.assertEqual(self.found(), [])

    def test_the_owners_word_confirms_and_does_not_verify(self):
        self.role(status="confirmed", evidence=["[[Confirmations]]"])
        self.assertEqual(self.found(), [])
        self.qualification(status="verified", evidence=["[[Confirmations]]"])
        self.assertIn("rank 3", self.found()[0])

    def test_a_paper_that_is_not_there(self):
        self.qualification(evidence=["[[raw/certificates/Lost.pdf]]"])
        self.assertEqual(self.found(), ["Eastmere First Aid - First Aid at Work: this evidence leads nowhere: [[raw/certificates/Lost.pdf]]"])

    def test_the_file_name_alone_is_enough_when_it_is_the_only_one(self):
        self.qualification(status="verified", evidence=["[[First Aid at Work.pdf]]"])
        self.assertEqual(self.found(), [])
        self.put("raw/records/First Aid at Work.pdf")
        self.assertIn("leads nowhere", self.found()[0])

    def test_a_cv_written_by_an_ai_backs_nothing(self):
        self.note("wiki/sources/CV 2023.md", {"type": "source", "status": "to-confirm", "evidence": [], "file": "[[raw/cvs/CV 2023.docx]]",
                                              "rank": 5, "kind": "CV", "doc-date": "2023"})
        self.role(status="own-record", evidence=["[[CV 2023]]"])
        self.assertIn("own-record, but its best evidence has rank 5", self.found()[0])

    def test_a_source_note_without_a_rank_takes_its_papers(self):
        self.note("wiki/sources/Offer.md", {"type": "source", "status": "verified", "evidence": [], "file": "[[raw/records/Offer letter.pdf]]",
                                            "rank": None, "kind": "offer letter", "doc-date": "2019"})
        self.role(status="verified", evidence=["[[Offer]]"])
        self.assertEqual(self.found(), [])

    def test_a_skill_may_rest_on_a_note_and_a_role_may_not(self):
        self.qualification(status="verified")
        self.skill("First aid", status="verified", evidence=["[[Eastmere First Aid - First Aid at Work]]"])
        self.assertEqual(self.found(), [])
        self.role(evidence=["[[Eastmere First Aid - First Aid at Work]]"])
        self.assertIn("leads nowhere", self.found()[0])

    def test_a_usable_note_without_evidence(self):
        self.skill("Cooking", status="confirmed")
        self.assertEqual(self.found(), ["Cooking: confirmed, but it names no evidence"])

    def test_an_official_paper_no_note_uses(self):
        self.qualification()
        self.assertEqual(vault_check.check_cited(self.root), ["not cited by any note: raw/records/Offer letter.pdf"])


class DatesAndDoubles(VaultCase):
    def test_certificates_that_run_out(self):
        self.qualification("A - Soon", expires=(date.today() + timedelta(days=100)).isoformat())
        self.qualification("A - Later", expires=(date.today() + timedelta(days=400)).isoformat())
        self.qualification("A - Old", expires="2020-01-31")
        found = vault_check.check_expiry(self.root)
        self.assertEqual([f.split(": ")[1] for f in found], ["A - Old", "A - Soon"])
        self.assertEqual(found[0], "expired 2020-01-31: A - Old")

    def test_a_course_that_should_be_finished_by_now(self):
        this_month, year = date.today().isoformat()[:7], date.today().year
        for name, expected in (("A - Past", "2020-06"), ("A - Past year", str(year - 1)), ("A - This month", this_month), ("A - This year", str(year)),
                               ("A - Next year", str(year + 1))):
            self.qualification(name, awarded=None, expected=expected)
        self.assertEqual([f.split("? ")[1] for f in vault_check.check_expiry(self.root)], ["A - Past", "A - Past year"])

    def test_how_early_to_warn_is_a_setting(self):
        self.qualification("A - Soon", expires=(date.today() + timedelta(days=100)).isoformat())
        self.setting("expiry-days: 180", "expiry-days: 30")
        self.assertEqual(vault_check.check_expiry(self.root), [])

    def test_two_credentials_on_one_certificate(self):
        self.qualification("A - Basic Beekeeping")
        self.qualification("A - Advanced Beekeeping")
        found = vault_check.check_duplicates(self.root)
        self.assertEqual(len(found), 1)
        self.assertIn("raw/certificates/First Aid at Work.pdf", found[0])

    def test_one_record_may_back_many_courses(self):
        for name in ("A - Course one", "A - Course two"):
            self.qualification(name, evidence=["[[raw/records/Training record.pdf]]"])
        self.assertEqual(vault_check.check_duplicates(self.root), [])

    def test_the_same_title_from_the_same_issuer(self):
        self.qualification("Sailing Club - Day Skipper", evidence=["[[a]]"], issuer="[[Sailing Club]]")
        self.qualification("Day-Skipper", evidence=["[[b]]"], issuer="[[Sailing Club]]")
        self.qualification("Day Skipper (old)", evidence=["[[c]]"], issuer="[[Other Club]]")
        self.assertEqual(len(vault_check.check_duplicates(self.root)), 1)

    def test_a_note_that_was_replaced_is_no_double(self):
        self.qualification("Sailing Club - Day Skipper", evidence=["[[a]]"])
        self.qualification("Day-Skipper", evidence=["[[b]]"], status="superseded")
        self.assertEqual(vault_check.check_duplicates(self.root), [])


class Views(VaultCase):
    def found(self, text):
        self.put("views/Test.base", text)
        return vault_check.check_bases(self.root)

    def test_a_good_view(self):
        self.assertEqual(self.found(BASE), [])

    def test_names_nobody_knows(self):
        self.assertEqual(self.found(BASE.replace("note.issuer", "issuerr")), ["views/Test.base: view All: unknown property issuerr"])
        self.assertEqual(self.found(BASE.replace("property: awarded", "property: awardedd")), ["views/Test.base: view All: unknown property awardedd"])
        self.assertEqual(self.found(BASE.replace("days_left: 'if", "other: 'if")), ["views/Test.base: view All: undefined formula formula.days_left"])

    def test_broken_yaml(self):
        self.assertIn("YAML error", self.found("views:\n  - name: [unclosed\n")[0])


class Profiles(VaultCase):
    NAME = "2027-01 Marlow Vale Rivers Agency - River Scientist"

    def application(self, organisation="[[Marlow Vale Rivers Agency]]", stage="drafting"):
        fields = dict.fromkeys(("position", "ref", "family", "found", "deadline", "applied", "follow-up", "outcome"), "")
        self.note(f"applications/{self.NAME}/{self.NAME}.md", {**fields, "type": "application", "organisation": organisation, "stage": stage})

    def organisation(self, days=None, body="## Company profile\n\nText.\n"):
        checked = {} if days is None else {"profile-checked": (date.today() - timedelta(days=days)).isoformat()}
        self.note("wiki/organisations/Marlow Vale Rivers Agency.md",
                  {"type": "organisation", "status": "to-confirm", "evidence": [], "kind": ["target"], "sector": "", **checked}, body)

    def found(self):
        return [f.split(": ", 1)[1] for f in vault_check.check_profiles(self.root)]

    def test_a_fresh_profile(self):
        self.application()
        self.organisation(5)
        self.assertEqual(self.found(), [])

    def test_an_employer_without_a_link(self):
        self.application("Marlow Vale Rivers Agency")
        self.assertEqual(self.found(), ["organisation is not linked to a company note: Marlow Vale Rivers Agency"])

    def test_no_profile_yet(self):
        self.application()
        self.organisation(body="Text.\n")
        self.assertEqual(self.found(), ["no company profile yet: Marlow Vale Rivers Agency"])

    def test_an_old_profile(self):
        self.application()
        self.organisation(70)
        self.assertEqual(self.found(), ["company profile is 70 days old: Marlow Vale Rivers Agency"])

    def test_closed_applications_are_left_alone(self):
        self.application("Marlow Vale Rivers Agency", "closed")
        self.assertEqual(self.found(), [])


if __name__ == "__main__":
    unittest.main()
