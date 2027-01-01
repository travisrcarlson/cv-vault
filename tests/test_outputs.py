"""CVs, letters and texts: built from notes that may be used, and not older than them."""
import unittest
from datetime import date

from helpers import VaultCase, notes
import vault_check

MSC = "University of Eastmere - Master of Science in Hydrology"


class Outputs(VaultCase):
    def cv(self, body="Text.\n", uses=("A - Alpha",), built="2026-12-10", front=True, rel="outputs/CV - Water.md", kind="cv"):
        head = f"---\ntype: {kind}\nbuilt: {built}\nuses:\n" + "".join(f"- '[[{u}]]'\n" for u in uses) + "---\n" if front else ""
        self.put(rel, head + "# Robin Ashdown\n\n" + body)
        return [p.split(": ", 1)[1] for p in vault_check.check_outputs(self.root)]

    def alpha(self, status="verified", updated="2026-12-01"):
        self.qualification("A - Alpha", status=status, updated=updated)

    def msc(self, **more):
        self.qualification(MSC, kind="degree", awarded=None, expected="2027-09", status="verified", updated="2026-12-01", **more)

    def test_a_clean_cv(self):
        self.alpha()
        self.assertEqual(self.cv(), [])

    def test_notes_that_may_not_be_used(self):
        for status in ("to-confirm", "superseded"):
            with self.subTest(status):
                self.qualification("A - " + status, status=status, updated="2026-12-01")
                self.assertEqual(self.cv(uses=("A - " + status,)), [f"uses a {status} note: A - {status}"])

    def test_a_note_that_is_not_there(self):
        self.assertEqual(self.cv(), ["no such note: A - Alpha"])

    def test_a_cv_older_than_its_notes(self):
        self.alpha(updated="2026-12-11")
        self.assertEqual(self.cv(), ["A - Alpha changed after this was built"])

    def test_a_change_on_the_day_it_was_built_is_noticed(self):
        today = date.today().isoformat()
        self.qualification("A - Alpha", status="verified")
        md = self.root / "outputs/CV - Water.md"
        self.assertEqual(self.cv(built=today), [])
        notes.remember_build(md, self.root)
        path = self.root / "wiki/qualifications/A - Alpha.md"
        path.write_text(path.read_text(encoding="utf-8").replace(f"updated: {today}", "updated: 2099-01-01"), encoding="utf-8")
        self.assertEqual(vault_check.check_outputs(self.root), [])                          # a new date alone is no change
        path.write_text(path.read_text(encoding="utf-8").replace("2024-03-15", "2024-03-16"), encoding="utf-8")
        self.assertEqual(vault_check.check_outputs(self.root), ["outputs/CV - Water.md: A - Alpha changed after this was built"])

    def test_a_text_changed_after_its_word_and_pdf_files_were_made(self):
        self.alpha()
        self.assertEqual(self.cv(), [])
        notes.remember_build(self.root / "outputs/CV - Water.md", self.root)
        self.assertEqual(self.cv("Other text.\n"), ["its text changed after it was built"])

    def test_a_line_about_references(self):
        self.alpha()
        for line in ("References available on request.", "References are available upon request"):
            self.assertIn("leave it out", self.cv(line + "\n")[0])

    def test_a_cv_has_to_say_when_it_was_built_and_from_what(self):
        self.assertIn("needs type and uses", self.cv(front=False)[0])
        self.alpha()
        self.assertIn("needs type and uses", self.cv(uses=())[0])

    def test_a_cv_that_is_not_built_yet_is_checked_all_the_same(self):
        """Without pandoc a CV may wait for its Word file for weeks. Its mistakes can't wait."""
        self.qualification("A - Alpha", status="to-confirm", updated="2026-12-01")
        self.msc()
        said = self.cv("References available on request.\n\n- MSc Hydrology, 2027\n", ("A - Alpha", MSC), built="")
        self.assertEqual([next((w for w in ("not built yet", "leave it out", "uses a to-confirm note", 'say "expected"') if w in s), s) for s in said],
                         ["not built yet", "leave it out", "uses a to-confirm note", 'say "expected"'])

    def test_letters_and_form_answers_are_checked_too(self):
        for kind in ("letter", "text"):
            with self.subTest(kind):
                self.assertEqual(self.cv(kind=kind), ["no such note: A - Alpha"])

    def test_an_unfinished_degree_has_to_say_so(self):
        self.msc()
        for line in ("- **MSc Hydrology**, University of Eastmere, 2027", "- M.Sc. in Hydrology, 2027", "- Master of Science in Hydrology"):
            with self.subTest(line):
                found = self.cv(line + "\n", (MSC,))
                self.assertEqual(len(found), 1)
                self.assertIn('not awarded yet, so say "expected"', found[0])
        for line in ("- MSc Hydrology, expected September 2027", "- MSc in Hydrology (in progress)", "- M.Sc. Hydrology, due 2027",
                     "I am studying part-time for an MSc in Hydrology.", "I expect to complete my MSc in Hydrology in September."):
            with self.subTest(line):
                self.assertEqual(self.cv(line + "\n", (MSC,)), [])

    def test_an_unfinished_degree_under_another_name(self):
        self.msc()
        self.assertIn("add the wording used here to cv-names", self.cv("- Hydrology degree, 2027\n", (MSC,))[0])
        (self.root / f"wiki/qualifications/{MSC}.md").unlink()
        self.msc(**{"cv-names": ["Hydrology degree"]})
        self.assertIn('say "expected"', self.cv("- Hydrology degree, 2027\n", (MSC,))[0])
        self.assertEqual(self.cv("- Hydrology degree, expected 2027\n", (MSC,)), [])

    def test_a_finished_degree_needs_no_such_word(self):
        self.qualification("University of Eastmere - BSc Environmental Science", kind="degree", awarded="2016-07", status="verified", updated="2026-12-01")
        self.assertEqual(self.cv("- BSc Environmental Science, 2016\n", ("University of Eastmere - BSc Environmental Science",)), [])

    def test_what_was_sent_is_left_alone(self):
        name = "2027-01 Marlow Vale Rivers Agency - River Scientist"
        for stage, problems in (("drafting", 1), ("submitted", 0)):
            fields = dict.fromkeys(("position", "ref", "family", "found", "deadline", "applied", "follow-up", "outcome"), "")
            path = self.root / f"applications/{name}/{name}.md"
            path.unlink(missing_ok=True)
            self.note(f"applications/{name}/{name}.md", {**fields, "type": "application", "organisation": "[[X]]", "stage": stage})
            self.assertEqual(len(self.cv(rel=f"applications/{name}/Robin Ashdown - CV.md")), problems)

    def files(self):
        return [p.split(": ", 1)[1] for p in vault_check.check_files(self.root)]

    def test_word_and_pdf_files_that_are_missing_or_outdated(self):
        self.alpha()
        self.cv(built="")
        self.assertEqual(self.files(), [])                                  # `outputs` says that it isn't built
        self.cv()
        self.assertEqual(self.files(), ["no Word or PDF file yet"])
        md = self.root / "outputs/CV - Water.md"
        for suffix in (".docx", ".pdf"):
            self.put(f"outputs/CV - Water{suffix}")
        notes.remember_build(md, self.root, (".docx", ".pdf"))
        self.assertEqual(self.files(), [])
        md.write_text(md.read_text(encoding="utf-8") + "A new line.\n", encoding="utf-8")
        self.assertEqual(self.files(), [])                                  # `outputs` says that the text changed
        notes.remember_build(md, self.root, (".docx",))                     # built again where LibreOffice is missing
        self.assertEqual(self.files(), ["the PDF file is older than the text, so don't send it"])
        notes.remember_build(md, self.root)                                 # and where pandoc is missing too
        self.assertEqual(self.files(), ["the PDF file is older than the text, so don't send it"])
        (self.root / "outputs/CV - Water.pdf").unlink()
        self.assertEqual(self.files(), ["no PDF file yet"])

    def test_form_answers_need_no_word_file(self):
        self.alpha()
        self.cv(kind="text")
        self.assertEqual(self.files(), [])

    def test_the_cv_check_names_the_file(self):
        self.cv("## Key strengths\n\n- Text\n")
        self.assertTrue(any(p.startswith("outputs/CV - Water.md: heading software may not know: Key strengths") for p in vault_check.check_ats(self.root)))


if __name__ == "__main__":
    unittest.main()
