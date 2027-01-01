"""The privacy check: what may not stand in a note, and what only looks like it."""
import unittest

from helpers import VaultCase
import vault_check


class Privacy(VaultCase):
    def found(self, text, rel="wiki/roles/X.md"):
        self.put(rel, text + "\n")
        return [p.split(": ")[-1] for p in vault_check.check_privacy(self.root) if p.startswith(rel)]

    def test_ordinary_lines_pass(self):
        for line in ("Managed a $1.2M budget across 2016-2023 inspections.", "Raised €40,000 for the trust.", "Cut costs by £12,000 a year.",
                     "Grew sales from 200 to 350 a month.", "Sampled 46 sites, 2019-2023.", "Course 2023-04-12, 120 hours, 98.5 %.",
                     "Certificate 0123 456 789.", "Order no. 555-010-0199.", "Born to lead.", "No date of birth here.",
                     "See https://example.com/0123456789/report.", "Read 1,200,000 records.", "ISBN 978-0-306-40615-7",
                     "Worked 12/2016 - 03/2019.", "Led 10 000 tests and 20 000 samples.", "Passport Office, 2019-2023.",
                     "Driving licence trainer, 2023-04-12."):
            with self.subTest(line):
                self.assertEqual(self.found(line), [])

    def test_pay(self):
        for line in ("Salary: 25,000 a month", "Paid £32,000", "€ 2.500 per month", "Wage of 14.50", "USD 90,000", "Gross 3 200 €", "remuneration 410"):
            with self.subTest(line):
                self.assertEqual(self.found(line), ["pay"])

    def test_identity_numbers_of_several_countries(self):
        for line in ("Passport no. AB1234567", "SSN 123-45-6789", "078-05-1120", "National Insurance QQ 12 34 56 C", "NINO: AB123456C",
                     "BSN 123456782", "Driving licence ASHDO 912345", "Social insurance number 130692544", "Service number 12345678", "ID card 99887766"):
            with self.subTest(line):
                self.assertIn("identity number", self.found(line))

    def test_bank_account(self):
        for line in ("GB29 NWBK 6016 1331 9268 19", "NL91ABNA0417164300"):
            with self.subTest(line):
                self.assertEqual(self.found(line), ["bank account"])

    def test_date_of_birth(self):
        for line in ("Date of birth: 1 January 1990", "DOB 01/01/1990", "born on 1 May 1990", "Birthday 3 March"):
            with self.subTest(line):
                self.assertEqual(self.found(line), ["date of birth"])

    def test_phone_numbers_of_several_countries(self):
        for line in ("Call 07700 900123", "+44 7700 900123", "+1 (555) 010-0199", "(555) 010-0199", "555-010-0199", "06-12345678", "020 7946 0123",
                     "+49 30 23125 000"):
            with self.subTest(line):
                self.assertEqual(self.found(line), ["phone"])

    def test_contact_details_belong_in_profile_and_referees(self):
        line = "Sam Field, sam.field@example.org, +44 7700 900456"
        self.assertEqual(self.found(line), ["email", "phone"])
        self.assertEqual(self.found(line, "wiki/Referees.md"), [])
        self.assertEqual(self.found(line, "wiki/Profile.md"), [])

    def test_a_cv_may_show_the_owners_own_details_and_nobody_elses(self):
        self.put("wiki/Profile.md", "- Phone: 07700 900123\n- Email: Robin.Ashdown@example.com\n")
        self.assertEqual(self.found("+44 7700 900123 | robin.ashdown@example.com", "outputs/CV.md"), [])
        self.assertEqual(self.found("+44 7700 900999 | other@example.com", "outputs/CV.md"), ["email", "phone"])

    def test_a_private_term_is_reported_by_its_number(self):
        self.put("_system/private-terms.txt", "# one on each line\nProject Kingfisher\nBlue\n")
        found = self.found("Led trials for project kingfisher.", "outputs/CV.md")
        self.assertEqual(found, ["private term #1"])
        self.assertEqual(self.found("Bluebell survey."), [])

    def test_papers_adverts_and_other_files_are_not_checked(self):
        for rel in ("raw/records/Contract.md", "outputs/CV.txt", "applications/2027-01 A - B/Advert.md"):
            self.assertEqual(self.found("Salary: 25,000", rel), [])


if __name__ == "__main__":
    unittest.main()
