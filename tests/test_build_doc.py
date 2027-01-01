"""build_doc.py: Word and PDF files that fit the page, and that application software can read."""
import contextlib
import io
import sys
import unittest
import zipfile
from unittest import mock

from helpers import NAME, VaultCase, needs, notes
import build_doc
import programs
import vault_check

HEAD = "---\ntype: %s\nuses:\n- '[[Profile]]'\n---\n"


@needs("pandoc", "soffice", "pdftotext", "pdfinfo")
class Build(VaultCase):
    def build(self, text, name="Robin Ashdown - CV", **more):
        md = self.tmp / f"{name}.md"
        md.write_text(text, encoding="utf-8")
        return build_doc.build(md, root=self.root, **more)

    def text(self, result):
        return programs.run("pdftotext", "-enc", "UTF-8", "-raw", result.pdf, "-")

    def size(self, result):
        return build_doc.docx.Document(str(result.docx)).styles["Normal"].font.size.pt

    def test_a_cv_on_one_a4_page(self):
        r = self.build(HEAD % "cv" + f"# {NAME}\n\n## Skills\n\nText.\n\n## Education\n\n- Point\n")
        self.assertTrue(r.pdf.exists() and r.docx.exists())
        self.assertEqual((r.size, r.pages, r.tables), ("A4", 1, 0))
        self.assertIn("595", programs.run("pdfinfo", r.pdf))

    def test_letter_size_paper_from_the_settings(self):
        self.setting("page: A4", "page: Letter")
        r = self.build(f"# {NAME}\n\nText.\n")
        self.assertEqual(r.size, "Letter")
        self.assertRegex(programs.run("pdfinfo", r.pdf), r"Page size:\s+61[12](\.\d+)? x 79[12]")

    def test_the_day_it_was_built_is_written_in_the_text(self):
        today = build_doc.dt.date.today().isoformat()
        r = self.build(HEAD % "cv" + f"# {NAME}\n\nText.\n")
        md = r.docx.with_suffix(".md")
        self.assertEqual(notes.read_note(md)[0]["built"], today)
        md.write_text(md.read_text(encoding="utf-8").replace(today, "2020-01-01"), encoding="utf-8")
        build_doc.build(md, root=self.root)
        self.assertEqual(md.read_text(encoding="utf-8").count("built: "), 1)
        self.assertEqual(notes.read_note(md)[0]["built"], today)

    def test_a_job_line_stays_with_its_first_bullet(self):
        r = self.build("# Name\n\n## Experience\n\n### Job\n\nOrg | 2020\n\n- Point\n")
        line = next(p for p in build_doc.docx.Document(str(r.docx)).paragraphs if p.text.startswith("Org"))
        self.assertTrue(line.paragraph_format.keep_with_next)

    def test_a_table_stops_a_cv_and_may_be_allowed(self):
        table = "# Name\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
        with self.assertRaisesRegex(build_doc.BuildError, "1 table"):
            self.build(table)
        self.assertEqual(self.build(table, ats=False).tables, 1)

    def test_too_many_pages_builds_nothing(self):
        long = f"# {NAME}\n\n" + ("Some words about work and training. " * 40 + "\n\n") * 14
        with self.assertRaisesRegex(build_doc.BuildError, "the limit is 2"):
            self.build(HEAD % "cv" + long)
        self.assertEqual([p.suffix for p in self.tmp.glob("Robin*")], [".md"])
        self.assertNotIn("built", (self.tmp / "Robin Ashdown - CV.md").read_text(encoding="utf-8"))
        self.assertGreater(self.build((HEAD % "cv").replace("type: cv", "type: cv\nmax-pages: 6") + long).pages, 2)

    def test_open_points_and_links_stop_the_build(self):
        for text, message in (("> [!question] To confirm\n> A date.\n", "open question"), ("> [!warning] Conflict\n> Two dates.\n", "conflict"),
                              ("See [[Calderbrook Water]].\n", "link")):
            with self.subTest(message), self.assertRaisesRegex(build_doc.BuildError, message):
                self.build(f"# {NAME}\n\n{text}")

    def test_no_joined_letters_in_the_pdf(self):
        line = "Officer, certified, conflict, attitude, offshore."
        r = self.build(f"# {NAME}\n\n{line}\n")
        self.assertIn(line, self.text(r))
        build_doc._no_ligatures(r.docx, self.tmp / "print.docx")
        with zipfile.ZipFile(self.tmp / "print.docx") as z:
            self.assertIn(b"-liga", z.read("word/styles.xml") + z.read("word/document.xml"))

    def test_real_bullets_normal_capitals_and_file_details(self):
        self.put("_system/settings.yaml", "name: Zoë O'Neill-Łukasz\n")
        r = self.build("# Zoë O'Neill-Łukasz\n\n## Work Experience\n\n- Point\n")
        text = self.text(r)
        self.assertIn("\u2022 Point", text)
        self.assertNotRegex(text, "[\ue000-\uf8ff]")
        self.assertIn("Work Experience", text)
        self.assertRegex(text, "Zoë O['’]Neill-Łukasz")
        details = build_doc.docx.Document(str(r.docx)).core_properties
        self.assertEqual((details.title, details.author), ("Zoë O'Neill-Łukasz - CV", "Zoë O'Neill-Łukasz"))

    def test_a_letter_fills_its_page_and_no_more(self):
        head, body = HEAD % "letter" + f"# {NAME}\n\n2 January 2027\n\nDear hiring team,\n\n", "Some words about work and training. " * 12 + "\n\n"
        short, long = self.build(head + body * 4, "Robin Ashdown - Cover letter"), self.build(head + body * 9, "Long letter")
        self.assertEqual((short.pages, long.pages), (1, 1))
        self.assertGreaterEqual(self.size(short), 11)
        self.assertLess(self.size(long), 11)
        with self.assertRaisesRegex(build_doc.BuildError, "the limit is 1"):
            self.build(head + body * 16, "Too long")


class WithoutPrograms(VaultCase):
    def without(self, *names):
        real = programs.find
        return mock.patch.object(programs, "find", lambda name: None if name in names else real(name))

    def test_a_text_gets_its_date_and_no_files(self):
        md = self.put("applications/2027-01 A - B/Form answers.md", HEAD % "text" + "# Form answers\n\nYes.\n")
        with mock.patch.object(programs, "find", lambda name: None):
            self.assertEqual(build_doc.build(md, root=self.root).pages, 0)
        self.assertEqual(notes.read_note(md)[0]["built"], build_doc.dt.date.today().isoformat())
        self.assertEqual([p.name for p in md.parent.iterdir()], ["Form answers.md"])
        self.assertIn(md.relative_to(self.root).as_posix(), notes.built_from(self.root))

    def test_without_pandoc_a_cv_is_dated_and_its_files_wait(self):
        md = self.put("outputs/CV - Water.md", HEAD % "cv" + f"# {NAME}\n\nText.\n")
        with self.without("pandoc", "soffice"):
            r = build_doc.build(md, root=self.root)
        self.assertEqual((r.docx, r.pdf), (None, None))
        self.assertRegex(r.waits, "^pandoc isn't installed.*winget install")
        self.assertEqual(notes.read_note(md)[0]["built"], build_doc.dt.date.today().isoformat())
        self.assertEqual([p.name for p in md.parent.iterdir()], ["CV - Water.md"])
        self.assertEqual(vault_check.check_files(self.root), ["outputs/CV - Water.md: no Word or PDF file yet"])

    def test_without_pandoc_a_faulty_text_still_stops_it(self):
        for text in ("> [!question] To confirm\n> A date.\n", "See [[Calderbrook Water]].\n", "| a | b |\n|---|---|\n| 1 | 2 |\n"):
            md = self.put("outputs/CV - Water.md", HEAD % "cv" + f"# {NAME}\n\n{text}")
            with self.subTest(text), self.without("pandoc", "soffice"), self.assertRaises(build_doc.BuildError):
                build_doc.build(md, root=self.root)
            self.assertNotIn("built", md.read_text(encoding="utf-8"))

    @needs("pandoc")
    def test_without_libreoffice_there_is_a_word_file(self):
        for kind in ("cv", "letter"):
            md = self.put(f"outputs/Robin Ashdown - {kind}.md", HEAD % kind + f"# {NAME}\n\nText.\n")
            with self.subTest(kind), self.without("soffice"):
                r = build_doc.build(md, root=self.root)
                self.assertTrue(r.docx.is_file())
                self.assertIsNone(r.pdf)
                self.assertRegex(r.waits, "^LibreOffice isn't installed")
        self.assertEqual({p.split(": ", 1)[1] for p in vault_check.check_files(self.root)}, {"no PDF file yet"})

    def test_what_it_prints(self):
        md = self.put("outputs/CV - Water.md", HEAD % "cv" + f"# {NAME}\n\nText.\n")
        out = io.StringIO()
        with self.without("pandoc", "soffice"), mock.patch.object(build_doc, "ROOT", self.root), contextlib.redirect_stdout(out), \
                mock.patch.object(sys, "argv", ["build_doc.py", str(md)]):
            self.assertEqual(build_doc.main(), 1)
        self.assertRegex(out.getvalue(), r"^CV - Water.md: checked and dated, but there is no Word or PDF file yet\. pandoc isn't installed")


if __name__ == "__main__":
    unittest.main()
