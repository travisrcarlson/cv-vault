"""The whole first run without an AI: from Robin Ashdown's pile of papers to a CV that passes every check."""
import csv
import unittest
from datetime import date, timedelta

from helpers import NAME, REPO, VaultCase, needs, notes
import ats_check
import build_doc
import copy_sources
import extract_text
import inventory
import vault_check

PAPERS = REPO / "examples" / "robin-ashdown" / "documents"
PRIVATE = ("Payslip June 2026.pdf", "Passport scan.jpg")

NEXT_YEAR = date.today().year + 1
CV = f"""---
type: cv
uses:
- '[[Profile]]'
- '[[Calderbrook Water - Water Quality Scientist]]'
- '[[Tarn Valley Rivers Trust - Field Technician]]'
- '[[University of Eastmere - Master of Science in Hydrology]]'
- '[[University of Eastmere - BSc (Hons) Environmental Science]]'
- '[[Eastmere First Aid - First Aid at Work]]'
---
# Robin Ashdown

Eastmere, United Kingdom | +44 7700 900123 | robin.ashdown@example.com

## Professional Summary

Environmental scientist with ten years in river and drinking water quality.

## Skills

- **Monitoring:** sampling plans, chain of custody, telemetry data

## Professional Experience

### Water Quality Scientist

Calderbrook Water, Eastmere | March 2019 – present

- Run the sampling programme for 46 sites and report the results to the regulator each month.

### Field Technician

Tarn Valley Rivers Trust, Eastmere | September 2016 – February 2019

- Took weekly samples at 18 river sites, and trained twelve volunteers to do the same.

## Education

- **MSc Hydrology**, University of Eastmere, expected September {NEXT_YEAR}
- **BSc (Hons) Environmental Science**, University of Eastmere, July 2016

## Certifications and Training

- First Aid at Work, Eastmere First Aid, March 2024
"""


class FirstRun(VaultCase):
    def search(self):
        self.opened = []

        def reader(path):
            self.opened.append(path.name)
            return inventory.first_text(path)
        return inventory.scan([PAPERS], [NAME], reader=reader)

    def notes_from_papers(self):
        """What someone would write after reading the papers."""
        self.put("wiki/Profile.md", (self.root / "wiki/Profile.md").read_text(encoding="utf-8").replace("status: to-confirm\nevidence: []",
                 'status: confirmed\nevidence: ["[[Confirmations]]"]').replace("- Email:", "- Email: robin.ashdown@example.com").replace("- Phone:", "- Phone: +44 7700 900123"))
        self.role(status="verified", start="2019-03-04", evidence=["[[raw/records/Offer letter - Calderbrook Water.pdf]]", "[[raw/cvs/Robin Ashdown CV 2023.docx]]"])
        self.role("Tarn Valley Rivers Trust - Field Technician", status="verified", organisation="[[Tarn Valley Rivers Trust]]", title="Field Technician",
                  start="2016-09", end="2019-02", evidence=["[[raw/letters/Reference - Sam Field.pdf]]"])
        self.qualification(status="verified", evidence=["[[raw/certificates/First Aid at Work certificate.pdf]]"], expires=(date.today() + timedelta(days=400)).isoformat())
        self.qualification("University of Eastmere - BSc (Hons) Environmental Science", status="verified", kind="degree", issuer="[[University of Eastmere]]",
                           awarded="2016-07-15", evidence=["[[raw/certificates/BSc diploma.pdf]]"])
        self.qualification("University of Eastmere - Master of Science in Hydrology", status="verified", kind="degree", issuer="[[University of Eastmere]]",
                           awarded=None, expected=f"{NEXT_YEAR}-09", evidence=["[[raw/certificates/Enrolment confirmation.pdf]]"])
        self.qualification("Eastmere Boat Safety - Safe Working on Water", status="verified", issuer="[[Eastmere Boat Safety]]", awarded="2022-05-12",
                           evidence=["[[raw/certificates/scan0007.pdf]]"])

    @needs("tesseract", "pdftoppm", "pdftotext")
    def test_the_search_sorts_the_pile_and_leaves_private_papers_closed(self):
        found = self.search()
        got = {i.path.name: (i.action, i.target) for i in found.items}
        self.assertEqual(got, {
            "BSc diploma.pdf": ("copy", "raw/certificates/BSc diploma.pdf"), "Enrolment confirmation.pdf": ("copy", "raw/certificates/Enrolment confirmation.pdf"),
            "First Aid at Work certificate.pdf": ("copy", "raw/certificates/First Aid at Work certificate.pdf"), "scan0007.pdf": ("copy", "raw/certificates/scan0007.pdf"),
            "First Aid at Work certificate (1).pdf": ("duplicate", ""), "Certificate - Kim Hollis.pdf": ("unsure", "raw/certificates/Certificate - Kim Hollis.pdf"),
            "Cover letter Calderbrook Water.docx": ("copy", "raw/cover-letters/Cover letter Calderbrook Water.docx"),
            "CV_RobinAshdown_2021.docx": ("copy", "raw/cvs/CV_RobinAshdown_2021.docx"), "Robin Ashdown CV 2023.docx": ("copy", "raw/cvs/Robin Ashdown CV 2023.docx"),
            "Reference - Sam Field.pdf": ("copy", "raw/letters/Reference - Sam Field.pdf"), "Offer letter - Calderbrook Water.pdf": ("copy", "raw/records/Offer letter - Calderbrook Water.pdf")})
        self.assertEqual(sorted(p.split("/")[-1] for p in found.private), sorted(PRIVATE))
        self.assertFalse(set(PRIVATE) & set(self.opened))

    @needs("tesseract", "pdftoppm", "pdftotext", "pdfinfo", "pandoc", "soffice")
    def test_from_papers_to_a_cv_that_passes_every_check(self):
        _, table = inventory.write_list(self.search(), self.root / "_system" / "ingest")
        self.assertEqual(copy_sources.copy_approved(table, self.root, "Robin, 2 January 2027", pause=0), 9)
        self.assertEqual(len(vault_check.check_cited(self.root)), 6)                # nothing has been read into the notes yet
        self.assertIn("4 March 2019", extract_text.extract(self.root / "raw/records/Offer letter - Calderbrook Water.pdf"))

        self.notes_from_papers()
        cv = self.put("outputs/CV - Water quality.md", CV)
        built = build_doc.build(cv, root=self.root)
        self.assertEqual(built.pages, 1)
        notes.rebuild_index(self.root)
        notes.append_log(self.root, "setup", "First papers and CV", ["9 papers, 6 notes"])
        for name, check in vault_check.CHECKS.items():
            with self.subTest(name):
                self.assertEqual(check(self.root), [])

        everything = b"".join(p.read_bytes() for p in self.root.rglob("*") if p.is_file())
        self.assertNotIn(b"HERON-", everything)
        with (self.root / "raw" / "manifest.csv").open(newline="", encoding="utf-8") as f:
            self.assertFalse({r["raw_path"].split("/")[-1] for r in csv.DictReader(f)} & set(PRIVATE))

    @needs("pandoc", "soffice", "pdftotext", "pdfinfo")
    def test_what_a_careless_writer_would_do_is_caught(self):
        for rel in ("records/Offer letter - Calderbrook Water.pdf", "cvs/Robin Ashdown CV 2023.docx", "letters/Reference - Sam Field.pdf", "certificates/scan0007.pdf",
                    "certificates/First Aid at Work certificate.pdf", "certificates/BSc diploma.pdf", "certificates/Enrolment confirmation.pdf"):
            self.put(f"raw/{rel}", rel)
        self.notes_from_papers()
        careless = (CV.replace("expected September", "September").replace("- '[[Profile]]'", "- '[[Profile]]'\n- '[[Data Analysis with R]]'")
                    .replace("## Skills", "References available on request.\n\n## Key strengths"))
        self.qualification("Data Analysis with R", status="to-confirm", evidence=["[[raw/cvs/Robin Ashdown CV 2023.docx]]"], awarded="2022")
        cv = self.put("outputs/CV - Water quality.md", careless)
        build_doc.build(cv, root=self.root)
        said = " / ".join(vault_check.check_outputs(self.root) + ats_check.check(cv, notes.load_settings(self.root)))
        for problem in ('not awarded yet, so say "expected"', "uses a to-confirm note: Data Analysis with R", "references are available: leave it out", "Key strengths", "no skills heading"):
            with self.subTest(problem):
                self.assertIn(problem, said)


if __name__ == "__main__":
    unittest.main()
