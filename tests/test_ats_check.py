"""ats_check.py: what application software can't read in a CV."""
import unittest

from helpers import NAME, SCRIPTS, VaultCase, needs, notes
import ats_check
import build_doc
import programs

GOOD = f"""---
type: cv
uses:
- '[[Profile]]'
---
# {NAME}

Eastmere, United Kingdom | +44 7700 900123 | robin.ashdown@example.com

## Professional Summary

Environmental scientist who runs river sampling, trains volunteers and writes clear reports on standard operating procedures (SOPs).

## Skills

- **Monitoring:** sampling plans, chain of custody and careful records for people who have to act on the results, following each SOP

## Professional Experience

### Water Quality Scientist

Calderbrook Water, Eastmere | March 2019 – present

- Run the sampling programme for 46 sites and report the results to the regulator each month.

### Field Technician

Tarn Valley Rivers Trust, Eastmere | October 2016 – November 2018

- Took weekly samples at 18 sites, and trained twelve volunteers.

## Education

- **MSc Hydrology**, University of Eastmere, expected September 2027
"""


class Text(VaultCase):
    def found(self, old="", new="", text=GOOD):
        self.assertIn(old, text)
        return " / ".join(ats_check.check_markdown(text.replace(old, new, 1) if old else text, notes.load_settings(self.root)))

    def test_a_good_cv(self):
        self.assertEqual(self.found(), "")

    def test_a_heading_nobody_knows_unless_the_owner_lists_it(self):
        self.assertIn("heading software may not know: Key strengths", self.found("## Professional Summary", "## Key strengths"))
        self.setting("headings: [] ", "headings: [Key strengths] ")
        self.assertEqual(self.found("## Professional Summary", "## Key strengths"), "")

    def test_sections_every_cv_has(self):
        self.assertIn("no education heading", self.found("## Education", "## Interests"))
        self.setting("sections: [experience, education, skills]", "sections: [experience, skills]")
        self.assertEqual(self.found("## Education", "## Interests"), "")

    def test_dates(self):
        self.assertIn("date range with only one year: October – November 2018", self.found("October 2016 – November 2018", "October – November 2018"))
        for good in ("2016 – 2018", "Oct 2016 - Nov 2018", "Sept 2016 – Present"):
            with self.subTest(good):
                self.assertEqual(self.found("October 2016 – November 2018", good), "")
        for bad in ("10/2016 – 11/2018", "October 2016", "since 2016"):
            with self.subTest(bad):
                self.assertIn("job needs 'Employer, place | Month YYYY – Month YYYY'", self.found("October 2016 – November 2018", bad))

    def test_short_forms(self):
        self.assertIn("short form never explained: SOP", self.found("standard operating procedures (SOPs)", "procedures"))
        self.assertIn("short form never explained: LIMS", self.found("careful records", "careful records in LIMS"))
        self.assertEqual(self.found("careful records", "careful records with GIS and a laboratory information management system (LIMS), and LIMS reports"), "")
        self.setting("abbreviations: [] ", "abbreviations: [LIMS] ")
        self.assertEqual(self.found("careful records", "careful records in LIMS"), "")

    def test_contact_details(self):
        self.assertIn("no email above the first heading", self.found(" | robin.ashdown@example.com", ""))
        self.assertIn("no phone above the first heading", self.found("+44 7700 900123 | ", ""))
        self.setting("contact: [email, phone] ", "contact: [email, linkedin] ")
        self.assertIn("no linkedin above the first heading", self.found())
        self.assertEqual(self.found("+44 7700 900123", "linkedin.com/in/example"), "")

    def test_the_first_line_is_the_name_from_the_settings(self):
        self.assertIn("the name alone, 'Robin Ashdown', not 'Dr Robin Ashdown'", self.found("# Robin", "# Dr Robin"))
        self.setting("name-on-cv:  ", "name-on-cv: Robin Ashdown, RN")
        self.assertEqual(self.found("# Robin Ashdown", "# Robin Ashdown, RN"), "")

    def test_without_settings_any_plain_name_will_do(self):
        for name, fine in (("Zoë O'Neill", True), ("Suharto", True), ("Jean-Luc de la Tour", True), ("Robin Ashdown, BSc", False), ("Robin | CV 2027", False)):
            with self.subTest(name):
                found = " ".join(ats_check.check_markdown(GOOD.replace("# Robin Ashdown", f"# {name}"), None))
                self.assertEqual("the name alone" not in found, fine)


@needs("pandoc", "soffice", "pdftotext", "pdfinfo")
class Files(VaultCase):
    def setUp(self):
        super().setUp()
        self.md = self.tmp / "Robin Ashdown - CV.md"
        self.md.write_text(GOOD, encoding="utf-8")

    def found(self):
        return " / ".join(ats_check.check(self.md, notes.load_settings(self.root)))

    def test_a_built_cv_reads_well_in_word_and_pdf(self):
        build_doc.build(self.md, root=self.root)
        self.assertEqual(self.found(), "")

    def test_of_a_letter_only_the_files_are_checked(self):
        self.md.write_text("---\ntype: letter\n---\n# Robin Ashdown\n\n**Reference MV-2027-014**\n\nDear team,\n\nI know the SOPs.\n", encoding="utf-8")
        self.assertEqual(self.found(), "")
        programs.run("pandoc", self.md, "-o", self.md.with_suffix(".docx"))
        self.assertEqual(self.found(), "Word: file details have no title or author")

    def test_a_symbol_bullet_and_missing_details_in_the_word_file(self):
        programs.run("pandoc", self.md, "-o", self.md.with_suffix(".docx"))
        self.assertIn("file details have no title or author", self.found())

    def test_word_files_made_elsewhere(self):
        import docx
        document = docx.Document()
        document.add_table(1, 2)
        document.sections[0].header.paragraphs[0].text = NAME
        document.save(self.md.with_suffix(".docx"))
        self.assertIn("Word: 1 table(s)", self.found())
        self.assertIn("Word: text in the header or footer", self.found())

    def test_a_pdf_that_is_a_picture(self):
        try:
            from PIL import Image
        except ModuleNotFoundError:
            self.skipTest("needs Pillow")
        Image.new("RGB", (600, 800), "white").save(self.md.with_suffix(".pdf"), "PDF")
        self.assertIn("PDF: hardly any readable text", self.found())


class TheStyleFile(unittest.TestCase):
    def test_the_word_style_file_holds_no_text(self):
        import docx
        document = docx.Document(str(SCRIPTS.parent / "templates" / "CV reference.docx"))
        self.assertFalse(document.core_properties.author.strip() and document.core_properties.author != "cv-vault")
        self.assertTrue({"heading 1", "heading 2", "heading 3"} <= {s.element.name_val for s in document.styles})


if __name__ == "__main__":
    unittest.main()
