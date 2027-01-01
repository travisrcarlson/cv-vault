"""Finding, copying and reading papers: inventory.py, copy_sources.py and extract_text.py."""
import contextlib
import csv
import io
import os
import unittest
from unittest import mock

from helpers import NAME, VaultCase, needs
import copy_sources
import extract_text
import inventory
import programs
import vault_check

MINE = f"This is to certify that {NAME} has successfully completed the course"


class Search(VaultCase):
    def make(self, rel, data=b"x"):
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def scan(self, *folders, text="", names=(NAME,), **more):
        """Search with every file reading as `text`, or as text[name]. Notes which files were opened."""
        self.opened = []

        def reader(path):
            self.opened.append(path.name)
            return text.get(path.name, "") if isinstance(text, dict) else text
        return inventory.scan([self.tmp / f for f in folders or ("Papers",)], list(names), reader=reader, **more)

    def one(self, name, text="", **more):
        self.make(f"Papers/{name}", name)
        found = self.scan(text={name: text}, **more)
        return next((i for i in found.items if i.path.name == name), None)

    # ---- what kind of paper

    def test_papers_are_sorted_by_name(self):
        for name, folder in (("First Aid certificate.pdf", "certificates"), ("BSc diploma.pdf", "certificates"), ("Transcript 2016.pdf", "certificates"),
                             ("Offer letter Calderbrook.pdf", "records"), ("employment_contract.pdf", "records"), ("Reference S Field.pdf", "letters"),
                             ("RobinAshdownCV2023.docx", "cvs"), ("My résumé.docx", "cvs"), ("Cover letter Calderbrook.docx", "cover-letters"),
                             ("Application form.docx", "forms"), ("Appraisal 2022.docx", "own-notes")):
            with self.subTest(name):
                self.assertEqual(self.one(name, f"{NAME} contract of employment").target, f"raw/{folder}/{name}")

    def test_a_name_that_says_nothing_is_opened_to_see(self):
        self.assertEqual(self.one("scan0001.pdf", MINE).target, "raw/certificates/scan0001.pdf")
        self.assertEqual(self.one("doc.pdf", f"We are pleased to offer you, {NAME}, the post").category, "record")
        self.assertIsNone(self.one("notes.txt", f"{NAME} shopping list"))

    def test_letters_inside_a_code_are_no_cv(self):
        self.assertIsNone(self.one("r6PcK_Q7Q2uj3Cv0O3NrUw_Project-Charter.docx", "Project charter"))

    # ---- whose paper

    def test_someone_elses_certificate_is_not_sure(self):
        item = self.one("Certificate Jo Bloggs.pdf", "This is to certify that Jo Bloggs has completed")
        self.assertEqual((item.action, item.reason), ("unsure", "your name isn't on its first page"))

    def test_a_scan_named_as_yours_is_copied(self):
        self.assertEqual(self.one("Ashdown Robin first aid certificate.jpg").action, "copy")
        self.assertEqual(self.one("First aid certificate.jpg").action, "unsure")

    def test_names_in_many_shapes(self):
        for name, text in (("Robin Ashdown", "ASHDOWN, Robin"), ("Robin Ashdown", "R. Ashdown"), ("Zoë O'Neill", "ZOE O'NEILL"), ("Anne-Marie Łukasz", "anne marie Łukasz"),
                           ("José García Márquez", "Jose Garcia Marquez"), ("Suharto", "Mr Suharto"), ("Robin Lee Ashdown", "R L Ashdown")):
            with self.subTest(text):
                self.assertTrue(inventory.names_owner(text, [name]))
        for name, text in (("Robin Ashdown", "Kim Ashdown"), ("Robin Ashdown", "Robin Hood"), ("Lee Ash", "Leeds Ashby"), ("", "anyone")):
            with self.subTest(text):
                self.assertFalse(inventory.names_owner(text, [name]))

    def test_a_former_name_counts(self):
        self.assertEqual(self.one("certificate.pdf", "certifies that Robin Marsh", names=(NAME, "Robin Marsh")).action, "copy")

    # ---- what stays closed

    def test_private_papers_are_never_opened(self):
        names = ["Payslip March.pdf", "pay-stub-04.pdf", "P60 2023.pdf", "W-2 2023.pdf", "Tax return 2022.pdf", "Bank statement.pdf", "Passport scan.jpg",
                 "Robin Ashdown passport.pdf", "driving licence.png", "Birth certificate.pdf", "Medical certificate.pdf", "COVID certificate.pdf",
                 "Sick note.pdf", "Mortgage offer.pdf", "Insurance certificate.pdf", "passwords.txt", "salary_letter.docx", "DBS certificate.pdf"]
        for name in names:
            self.make(f"Papers/{name}", name)
        found = self.scan(text=MINE)
        self.assertEqual((self.opened, found.items, len(found.private)), ([], [], len(names)))
        self.assertEqual(found.left_out["private papers, by their names (never opened)"], len(names))

    def test_a_cv_for_a_bank_is_still_a_cv(self):
        self.assertEqual(self.one("Robin Ashdown CV - Example Bank.docx", NAME).category, "cv")

    def test_a_private_paper_with_a_plain_name_is_left_out_after_its_first_page(self):
        self.assertIsNone(self.one("Certificate (4).pdf", f"COVID-19 vaccination certificate {NAME}"))
        self.assertIsNone(self.one("document.pdf", f"{NAME} Net pay 1,900"))

    def test_only_so_many_nameless_files_are_opened(self):
        for n in range(12):
            self.make(f"Papers/file{n:02}.pdf", str(n))
        self.make("Papers/First aid certificate.pdf", "c")
        found = self.scan(text=MINE, read_limit=5)
        self.assertEqual(len(self.opened), 6)
        self.assertEqual(found.left_out["not opened, because 5 files with nothing in their names had been"], 7)

    def test_folders_of_programs_and_other_vaults_are_passed_by(self):
        for folder in ("node_modules/x", ".hidden", "AppData/Local", "Old vault/raw/cvs"):
            self.make(f"Papers/{folder}/Robin Ashdown CV.docx", folder)
        self.make("Papers/Old vault/_system/cv-vault.yaml")
        self.make("Papers/~$Robin Ashdown CV.docx")
        self.assertEqual(self.scan(text=NAME).items, [])

    # ---- the same file twice

    def test_identical_files_are_taken_once_with_the_clean_name(self):
        self.make("Papers/Offer letter (1).pdf", "same")
        self.make("Papers/Offer letter.pdf", "same")
        got = {i.action: i for i in self.scan(text=f"{NAME} offer letter").items}
        self.assertEqual(got["copy"].path.name, "Offer letter.pdf")
        self.assertEqual(got["duplicate"].reason, "same file as Papers/Offer letter.pdf")

    def test_identical_files_with_other_names_get_a_warning(self):
        self.make("Papers/Basic beekeeping certificate.pdf", "same")
        self.make("Papers/Advanced beekeeping certificate.pdf", "same")
        self.assertIn("one may be mislabelled", next(i for i in self.scan(text=MINE).items if i.action == "duplicate").reason)

    def test_the_same_name_with_other_content_gets_a_number(self):
        self.make("Papers/Certificate.pdf", "one")
        self.make("More/Certificate.pdf", "two")
        self.assertEqual([i.target for i in self.scan("Papers", "More", text=MINE).items], ["raw/certificates/Certificate.pdf", "raw/certificates/Certificate - 2.pdf"])

    def test_what_the_vault_has_is_not_listed_again(self):
        path = self.make("Papers/Certificate.pdf", "one")
        found = self.scan(text=MINE, pinned={inventory.sha256(path): "raw/certificates/Old name.pdf"})
        self.assertEqual((found.items, found.left_out["already in the vault"]), ([], 1))

    def test_a_new_file_never_takes_a_name_that_is_in_use(self):
        self.make("Papers/Certificate.pdf", "new")
        self.assertEqual(self.scan(text=MINE, pinned={"0" * 64: "raw/certificates/certificate.pdf"}).items[0].target, "raw/certificates/Certificate - 2.pdf")

    def test_a_file_that_cannot_be_read_is_listed_and_not_fatal(self):
        bad, real = self.make("Papers/Online only CV.docx", "a"), inventory.sha256
        self.make("Papers/Good CV.docx", "b")
        with mock.patch.object(inventory, "sha256", lambda p: (_ for _ in ()).throw(OSError(5, "Input/output error")) if p == bad else real(p)):
            self.assertEqual(sorted(i.action for i in self.scan(text=NAME).items), ["copy", "unreadable"])

    # ---- the list

    def test_files_that_are_not_about_a_career_are_named_in_the_list(self):
        for n in range(103):
            self.make(f"Papers/recipe {n:03}.txt", str(n))
        found = self.scan(text="soup")
        self.assertEqual((found.left_out["not about your career"], len(found.others)), (103, 103))
        text = inventory.write_list(found, self.tmp / "list", "2027-01-02")[0].read_text(encoding="utf-8")
        self.assertIn("- Papers/recipe 000.txt\n", text)
        self.assertIn("- and 3 more\n", text)

    def test_a_scan_without_text_is_not_called_off_topic(self):
        """No text says nothing about what a paper is: the scan reader may be missing."""
        for name in ("scan0007.pdf", "scan0007 (1).pdf"):
            self.make(f"Papers/{name}", "a scan")
        for name in ("soup.txt", "empty.txt"):
            self.make(f"Papers/{name}", name)
        found = self.scan(text={"soup.txt": "soup"})
        self.assertEqual([(i.path.name, i.action) for i in found.items], [("scan0007.pdf", "unreadable"), ("scan0007 (1).pdf", "duplicate")])
        self.assertEqual(found.others, ["Papers/empty.txt", "Papers/soup.txt"])
        text = inventory.write_list(found, self.tmp / "list", "2027-01-02")[0].read_text(encoding="utf-8")
        self.assertIn("## Could not be read (1)", text)
        self.assertIn("| Papers/scan0007.pdf | ? | no text could be read, and its name doesn't say what it is |", text)

    def test_the_missing_scan_reader_is_named_only_when_it_matters(self):
        def run(missing):
            out, real = io.StringIO(), programs.find
            with mock.patch.object(inventory, "ROOT", self.root), contextlib.redirect_stdout(out), \
                    mock.patch.object(programs, "find", lambda name: None if name in missing else real(name)):
                self.assertEqual(inventory.main([str(self.tmp / "Papers")]), 0)
            return out.getvalue()
        self.make("Papers/soup.txt", "soup")
        self.assertNotIn("isn't installed", run({"tesseract", "soffice"}))
        self.make("Papers/old.doc", "an old Word file")
        said = run({"tesseract", "soffice"})
        self.assertIn("LibreOffice isn't installed here", said)
        self.assertNotIn("tesseract", said)                                 # it reads scans, and there is none

    def test_the_list_to_read_and_the_list_to_copy(self):
        self.make("Papers/Robin CV.docx", "a")
        self.make("Papers/Certificate | Jo.pdf" if os.name != "nt" else "Papers/Certificate Jo.pdf", "b")
        md, table = inventory.write_list(self.scan(text={"Robin CV.docx": NAME}), self.tmp / "list", "2027-01-02")
        text = md.read_text(encoding="utf-8")
        self.assertIn("## To copy (1)", text)
        self.assertIn("| 1 | Papers/Robin CV.docx | cv |", text)
        self.assertIn("## Not sure (1)", text)
        self.assertEqual(table.read_text(encoding="utf-8").splitlines()[0], "# approved: no")
        self.assertEqual(inventory.write_list(self.scan(text=NAME), self.tmp / "list", "2027-01-02")[0].name, "Ingest list 2027-01-02 - 2.md")


class Copy(VaultCase):
    def setUp(self):
        super().setUp()
        papers = self.tmp / "Papers"
        papers.mkdir()
        self.texts = {"A certificate.pdf": MINE, "B certificate.pdf": MINE, "C certificate.pdf": "someone else"}
        for name in self.texts:
            (papers / name).write_bytes(name.encode())
            os.utime(papers / name, (1_000_000_000, 1_000_000_000))
        found = inventory.scan([papers], [NAME], reader=lambda p: self.texts[p.name])
        self.papers, (_, self.list) = papers, inventory.write_list(found, self.root / "_system" / "ingest")

    def copied(self):
        return sorted(p.name for p in (self.root / "raw").rglob("*.pdf"))

    def copy(self, **more):
        return copy_sources.copy_approved(self.list, self.root, more.pop("by", "Robin, 2 January 2027"), pause=0, **more)

    def test_what_was_approved_is_copied_once(self):
        self.assertEqual(self.copy(), 2)
        self.assertEqual(self.copied(), ["A certificate.pdf", "B certificate.pdf"])
        self.assertEqual(vault_check.check_raw(self.root), [])
        self.assertEqual(self.copy(), 0)
        self.assertTrue(self.list.read_text(encoding="utf-8").startswith("# approved: yes | Robin, 2 January 2027\n"))

    def test_numbers_left_out_and_numbers_added(self):
        self.assertEqual(self.copy(leave_out=(1,), also=(3,)), 2)
        self.assertEqual(self.copied(), ["B certificate.pdf", "C certificate.pdf"])

    def test_numbers_that_are_not_on_the_list_stop_it(self):
        with self.assertRaisesRegex(ValueError, "not on the list: 9"):
            self.copy(leave_out=(9,))
        self.assertEqual(self.copied(), [])

    def test_nothing_is_copied_without_a_yes(self):
        with self.assertRaises(PermissionError):
            self.copy(by=" ")
        self.assertEqual(self.copied(), [])

    def test_the_originals_are_not_touched(self):
        path = self.papers / "A certificate.pdf"
        before = path.read_bytes(), path.stat().st_mtime
        self.copy()
        self.assertEqual((path.read_bytes(), path.stat().st_mtime), before)

    def test_a_file_that_changed_after_the_list_was_made(self):
        (self.papers / "A certificate.pdf").write_bytes(b"other")
        with self.assertRaisesRegex(OSError, "make the list again"):
            self.copy()
        self.assertEqual((self.copied(), vault_check.check_raw(self.root)), ([], []))

    def test_raw_files_that_were_changed_added_or_lost(self):
        self.copy()
        (self.root / "raw/certificates/A certificate.pdf").write_bytes(b"!")
        (self.root / "raw/certificates/B certificate.pdf").unlink()
        self.put("raw/certificates/Stray.pdf")
        self.put("raw/inbox/Waiting.pdf")
        self.assertEqual(vault_check.check_raw(self.root), ["changed: raw/certificates/A certificate.pdf", "missing: raw/certificates/B certificate.pdf",
                                                            "unlisted: raw/certificates/Stray.pdf"])

    def test_one_paper_from_elsewhere_is_copied(self):
        path = self.papers / "A certificate.pdf"
        self.assertEqual(copy_sources.file_one(path, "certificates", self.root), "raw/certificates/A certificate.pdf")
        self.assertTrue(path.exists())

    def test_one_paper_from_the_inbox_is_moved(self):
        path = self.put("raw/inbox/Reference [S Field] #2.pdf")
        self.assertEqual(copy_sources.file_one(path, "letters", self.root), "raw/letters/Reference (S Field) -2.pdf")
        self.assertFalse(path.exists())
        with (self.root / "raw/manifest.csv").open(newline="", encoding="utf-8") as f:
            self.assertEqual([(r["source_path"], r["rank"]) for r in csv.DictReader(f)], [("raw/inbox", "2")])

    def test_the_same_content_is_filed_once(self):
        self.copy()
        again = self.put("raw/inbox/Another name.pdf", b"A certificate.pdf")
        with self.assertRaisesRegex(copy_sources.AlreadyThere, "in the vault already, as raw/certificates/A certificate.pdf"):
            copy_sources.file_one(again, "certificates", self.root)
        self.assertTrue(again.exists())

    def test_the_same_name_gets_a_number(self):
        self.copy()
        other = self.put("raw/inbox/A certificate.pdf", b"other content")
        self.assertEqual(copy_sources.file_one(other, "certificates", self.root), "raw/certificates/A certificate - 2.pdf")


class Read(VaultCase):
    @needs("tesseract", "pdftoppm", "pdftotext")
    def test_a_scan_is_read_by_character_recognition(self):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ModuleNotFoundError:
            self.skipTest("needs Pillow to draw the scan")
        picture = Image.new("RGB", (1100, 300), "white")
        ImageDraw.Draw(picture).text((40, 100), "FIRST AID 2024", fill="black", font=ImageFont.load_default(size=90))
        picture.save(self.tmp / "scan.pdf", "PDF", resolution=150)
        text = extract_text.extract(self.tmp / "scan.pdf")
        self.assertIn("FIRST AID", text)
        self.assertIn("2024", text)

    def test_word_with_a_table(self):
        import docx
        document = docx.Document()
        document.add_paragraph("Certificate of Completion")
        document.add_table(1, 2).rows[0].cells[1].text = "120 hours"
        document.save(self.tmp / "c.docx")
        text = extract_text.extract(self.tmp / "c.docx")
        self.assertIn("Certificate of Completion", text)
        self.assertIn("120 hours", text)

    def test_what_cannot_be_read_says_so(self):
        (self.tmp / "x.zip").write_bytes(b"PK")
        (self.tmp / "empty.txt").write_text(" \n")
        for name, message in (("x.zip", "can't read .zip files"), ("empty.txt", "no text found")):
            with self.subTest(name), self.assertRaisesRegex(ValueError, message):
                extract_text.extract(self.tmp / name)

    def test_a_missing_program_is_named(self):
        (self.tmp / "x.pdf").write_bytes(b"%PDF-1.4")
        with mock.patch.object(programs, "find", lambda name: None), self.assertRaisesRegex(programs.Missing, "poppler isn't installed.*brew install poppler"):
            extract_text.extract(self.tmp / "x.pdf")


if __name__ == "__main__":
    unittest.main()
