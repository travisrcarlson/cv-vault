"""notes.py: settings, reading, checking, writing, the index and the log."""
import os
import subprocess
import sys
import unittest

from helpers import VaultCase, notes
import vault_check


class Settings(VaultCase):
    def test_no_file_gives_the_defaults(self):
        (self.root / "_system" / "settings.yaml").unlink()
        self.assertEqual(notes.load_settings(self.root), notes.DEFAULT_SETTINGS)

    def test_what_is_filled_in_wins_and_the_rest_keeps_its_default(self):
        self.put("_system/settings.yaml", "name: Zoë O'Neill\ncv:\n  max-pages: 3\n  headings:\n")
        got = notes.load_settings(self.root)
        self.assertEqual((got["name"], got["cv"]["max-pages"], got["cv"]["headings"], got["page"]), ("Zoë O'Neill", 3, [], "A4"))

    def test_the_name_on_the_cv_is_the_name_unless_it_is_given(self):
        self.assertEqual(notes.load_settings(self.root)["name-on-cv"], "Robin Ashdown")
        self.setting("name-on-cv:  ", "name-on-cv: Robin Ashdown, RN")
        self.assertEqual(notes.load_settings(self.root)["name-on-cv"], "Robin Ashdown, RN")

    def test_defaults_are_never_changed_by_a_vault(self):
        self.put("_system/settings.yaml", "contact: [email]\ncv: {abbreviations: [QGIS]}\n")
        notes.load_settings(self.root)
        self.assertEqual(notes.DEFAULT_SETTINGS["cv"]["abbreviations"], [])


class Notes(VaultCase):
    def test_a_value_that_is_not_allowed_is_refused(self):
        with self.assertRaisesRegex(ValueError, "status 'probable' is not one of"):
            self.role(status="probable")

    def test_an_existing_note_is_not_overwritten(self):
        self.role()
        with self.assertRaises(FileExistsError):
            self.role()

    def test_an_update_keeps_fields_it_does_not_know(self):
        path = self.role(custom="x")
        fields, body = notes.read_note(path)
        notes.write_note(path, {"type": "role", "status": "to-confirm"}, body, update=True, root=self.root)
        self.assertEqual(notes.read_note(path)[0]["custom"], "x")

    def test_a_year_alone_stays_a_year(self):
        path = self.role(start="2016")
        self.assertIn("start: '2016'", path.read_text(encoding="utf-8"))
        self.assertEqual(notes.read_note(path)[0]["start"], "2016")

    def test_a_missing_field_is_named(self):
        path = self.role()
        path.write_text(path.read_text(encoding="utf-8").replace("title: Water Quality Scientist\n", ""), encoding="utf-8")
        self.assertEqual(vault_check.check_notes(self.root),
                         ["wiki/roles/Calderbrook Water - Water Quality Scientist.md: missing field title"])

    def test_an_expiry_date_needs_its_day(self):
        path = self.qualification(expires="2027-03-14")
        path.write_text(path.read_text(encoding="utf-8").replace("2027-03-14", "2027-03"), encoding="utf-8")
        found = vault_check.check_notes(self.root)
        self.assertEqual(len(found), 1)
        self.assertIn("expires '2027-03' must be YYYY-MM-DD", found[0])

    def test_awarded_and_expected_cannot_both_stand(self):
        with self.assertRaisesRegex(ValueError, "both awarded and expected"):
            self.qualification(awarded="2026", expected="2027")

    def test_a_qualification_needs_evidence(self):
        with self.assertRaisesRegex(ValueError, "evidence is empty"):
            self.qualification(evidence=[])

    def test_a_note_with_broken_front_matter_is_reported_not_fatal(self):
        self.put("wiki/roles/Broken.md", "---\ntype: [role\n---\nText.\n")
        self.assertEqual(vault_check.check_notes(self.root), ["wiki/roles/Broken.md: no readable front matter"])


class IndexAndLog(VaultCase):
    def test_files_have_the_same_line_ends_on_every_computer(self):
        path = self.skill("Bookkeeping")
        notes.rebuild_index(self.root)
        notes.append_log(self.root, "documents", "x", ["y"])
        for written in (path, self.root / "index.md", self.root / "log.md"):
            self.assertNotIn(b"\r", written.read_bytes(), written.name)

    def test_the_index_lists_every_note_with_its_first_sentence(self):
        before = notes.rebuild_index(self.root)
        self.note("wiki/skills/Café work.md", {"type": "skill", "status": "to-confirm", "evidence": [], "category": "soft", "level": ""},
                  "# Heading\n\nServing [[Calderbrook Water|people]] well. More.\n")
        self.assertEqual(notes.rebuild_index(self.root), before + 1)
        self.assertIn("- [[Café work]] — Serving people well.\n", (self.root / "index.md").read_text(encoding="utf-8"))
        self.assertEqual(vault_check.check_index(self.root), [])

    def test_a_note_missing_from_the_index_is_reported(self):
        self.skill("Bookkeeping")
        self.assertEqual(vault_check.check_index(self.root), ["not in index.md: wiki/skills/Bookkeeping.md"])

    def test_the_log_is_added_to(self):
        before = (self.root / "log.md").read_text(encoding="utf-8")
        notes.append_log(self.root, "documents", "First aid certificate", ["one", "two"])
        after = (self.root / "log.md").read_text(encoding="utf-8")
        self.assertTrue(after.startswith(before))
        self.assertRegex(after[len(before):], r"^\n## \[\d{4}-\d\d-\d\d\] documents \| First aid certificate\n- one\n- two\n$")


class Console(VaultCase):
    def test_accents_and_dashes_print_on_a_console_that_is_not_utf8(self):
        self.put("wiki/roles/Zoë – Łódź.md", "---\ntype: role\n---\n")
        done = subprocess.run([sys.executable, str(self.root / "_system/scripts/vault_check.py"), "notes"], capture_output=True,
                              env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.stderr, b"")
        self.assertIn("Zoë – Łódź.md".encode("utf-8"), done.stdout)


if __name__ == "__main__":
    unittest.main()
