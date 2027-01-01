"""make_vault.py: a new vault, and an update that leaves the owner's work alone."""
import json
import os
import subprocess
import sys
import unittest

from helpers import NAME, SKILL, STARTER, VaultCase, make_vault, notes
import vault_check


def tree(root):
    """Every file below root and what is in it."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class New(VaultCase):
    def test_it_has_every_folder_file_rule_and_script(self):
        self.assertEqual(vault_check.check_structure(self.root), [])
        rules = {p.name for p in (self.root / "_system" / "rules").iterdir()}
        self.assertEqual(rules, {p.name for p in (SKILL / "references").glob("*.md")} - {"setup.md"})
        self.assertEqual({p.name for p in (self.root / "_system" / "scripts").iterdir()}, {p.name for p in (STARTER / "_system" / "scripts").glob("*.py")})

    def test_nothing_is_left_to_fill_in_but_the_templates(self):
        for rel, data in tree(self.root).items():
            if rel.endswith((".md", ".yaml", ".base", ".csv", ".txt")) and "/templates/" not in rel:
                with self.subTest(rel):
                    self.assertNotIn(b"{{", data)

    def test_its_rules_are_the_skills_with_links_that_work(self):
        text = (self.root / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("## Rules that always hold", text)
        self.assertNotIn("Find the vault first", text)
        self.assertNotIn("](references/", text)
        for link in make_vault.re.findall(r"\]\((_system/rules/[^)#]+)", text):
            self.assertTrue((self.root / link).is_file(), link)

    def test_settings_hold_the_answers_and_keep_their_notes(self):
        make_vault.new(self.tmp / "b", 'Zoë "Zo" O\'Neill: RN', "letter", "Canadian")
        got = notes.load_settings(self.tmp / "b")
        self.assertEqual((got["name"], got["page"], got["spelling"]), ('Zoë "Zo" O\'Neill: RN', "Letter", "Canadian"))
        text = (self.tmp / "b/_system/settings.yaml").read_text(encoding="utf-8")
        self.assertIn("# A4 or Letter", text)
        self.assertEqual(len(text.splitlines()), len((STARTER / "_system/settings.yaml").read_text(encoding="utf-8").splitlines()))

    def test_a_folder_that_is_a_vault_is_refused(self):
        before = tree(self.root)
        with self.assertRaisesRegex(make_vault.VaultError, "is a CV vault already, version"):
            make_vault.new(self.root)
        self.assertEqual(tree(self.root), before)

    def test_a_folder_with_a_file_the_vault_needs_is_refused_and_untouched(self):
        other = self.tmp / "other"
        other.mkdir()
        (other / "log.md").write_text("mine")
        with self.assertRaisesRegex(make_vault.VaultError, "already has log.md. Choose an empty folder. Nothing was written"):
            make_vault.new(other)
        self.assertEqual(tree(other), {"log.md": b"mine"})

    def test_files_it_does_not_need_are_no_trouble(self):
        other = self.tmp / "other"
        other.mkdir()
        (other / "holiday.jpg").write_bytes(b"x")
        make_vault.new(other, NAME)
        self.assertEqual((other / "holiday.jpg").read_bytes(), b"x")

    def test_an_odd_page_size_is_refused(self):
        with self.assertRaisesRegex(make_vault.VaultError, "A4 or Letter, not A5"):
            make_vault.new(self.tmp / "c", page="A5")
        self.assertFalse((self.tmp / "c").exists())


class Update(VaultCase):
    SCRIPT, RULE = "_system/scripts/notes.py", "_system/rules/evidence.md"

    def old(self, rel, text="old version\n"):
        """Make a skill file look as if an earlier version had put it there."""
        self.put(rel, text.encode())
        path = self.root / make_vault.RECORD
        record = json.loads(path.read_text(encoding="utf-8"))
        record["managed"][rel] = make_vault._sha(text.encode())
        path.write_text(json.dumps(record), encoding="utf-8")

    def test_a_vault_that_is_current_stays_as_it_is(self):
        before = tree(self.root)
        self.assertEqual(make_vault.update(self.root), {"replaced": [], "added": [], "kept_copy": []})
        self.assertEqual(tree(self.root), before)

    def test_old_scripts_and_rules_are_replaced(self):
        self.old(self.SCRIPT)
        self.old(self.RULE)
        done = make_vault.update(self.root)
        self.assertEqual((sorted(done["replaced"]), done["kept_copy"]), ([self.RULE, self.SCRIPT], []))
        self.assertEqual((self.root / self.SCRIPT).read_bytes(), (STARTER / self.SCRIPT).read_bytes())

    def test_a_skill_file_the_owner_changed_is_kept_as_a_copy(self):
        self.put(self.RULE, "my own words\n")
        done = make_vault.update(self.root)
        self.assertEqual(done["kept_copy"], [self.RULE])
        copies = list((self.root / "_system" / "replaced").rglob("evidence.md"))
        self.assertEqual([c.read_text(encoding="utf-8") for c in copies], ["my own words\n"])

    def test_what_the_owner_wrote_is_never_touched(self):
        mine = ["_system/settings.yaml", "_system/my-rules.md", "_system/private-terms.txt", "_system/scan/employers.csv", "_system/scan/settings.yaml",
                "_system/templates/Template - Role.md", "views/Career.base", "Dashboard.md", "log.md", "wiki/Profile.md", "Job leads.md"]
        for rel in mine:
            self.put(rel, "mine\n")
        self.old(self.SCRIPT)
        make_vault.update(self.root)
        self.assertEqual({(self.root / rel).read_text(encoding="utf-8") for rel in mine}, {"mine\n"})

    def test_a_lost_script_comes_back_and_a_note_that_was_removed_does_not(self):
        (self.root / self.SCRIPT).unlink()
        (self.root / "Interview stories.md").unlink()
        self.assertEqual(make_vault.update(self.root)["added"], [self.SCRIPT])
        self.assertFalse((self.root / "Interview stories.md").exists())

    def test_a_starter_file_that_is_new_in_this_version_is_added(self):
        path = self.root / make_vault.RECORD
        record = json.loads(path.read_text(encoding="utf-8"))
        record["made"].remove("views/Companies.base")
        path.write_text(json.dumps(record), encoding="utf-8")
        (self.root / "views/Companies.base").unlink()
        self.assertEqual(make_vault.update(self.root)["added"], ["views/Companies.base"])

    def test_without_a_record_the_scripts_are_replaced_and_kept(self):
        (self.root / make_vault.RECORD).unlink()
        self.put(self.SCRIPT, "old\n")
        done = make_vault.update(self.root)
        self.assertEqual((done["replaced"], done["added"], done["kept_copy"]), ([self.SCRIPT], [], [self.SCRIPT]))

    def test_the_version_moves_on(self):
        text = (self.root / make_vault.MARK).read_text(encoding="utf-8")
        self.old(make_vault.MARK, text.replace(make_vault.version_of(), "0.9.0"))
        self.assertEqual(make_vault.version_of(self.root), "0.9.0")
        self.assertEqual(make_vault.update(self.root)["replaced"], [make_vault.MARK])
        self.assertEqual(make_vault.version_of(self.root), make_vault.version_of())

    def test_an_older_skill_does_not_touch_a_newer_vault(self):
        text = (self.root / make_vault.MARK).read_text(encoding="utf-8")
        self.put(make_vault.MARK, text.replace(make_vault.version_of(), "10.0.0"))
        self.put(self.SCRIPT, "newer\n")
        with self.assertRaisesRegex(make_vault.VaultError, "has version 10.0.0, which is newer than this skill"):
            make_vault.update(self.root)
        self.assertEqual((self.root / self.SCRIPT).read_text(encoding="utf-8"), "newer\n")

    def test_a_folder_that_is_no_vault_is_refused(self):
        with self.assertRaisesRegex(make_vault.VaultError, "is not a CV vault"):
            make_vault.update(self.tmp)


class CommandLine(VaultCase):
    def run_it(self, *args):
        done = subprocess.run([sys.executable, str(SKILL / "scripts/make_vault.py"), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout

    def test_new_then_update_then_version(self):
        code, said = self.run_it("new", self.tmp / "b", "--name", "Zoë Łukasz", "--page", "Letter")
        self.assertEqual(code, 0)
        self.assertIn("Made a CV vault in", said)
        self.assertEqual(self.run_it("version", self.tmp / "b"), (0, make_vault.version_of() + "\n"))
        self.assertIn("0 files replaced, 0 added", self.run_it("update", self.tmp / "b")[1])

    def test_a_refusal_is_one_line(self):
        code, said = self.run_it("new", self.root)
        self.assertEqual((code, said.count("\n")), (1, 1))
        self.assertTrue(said.startswith("STOPPED: "))

    def test_it_warns_about_a_vault_inside_another_or_in_a_repository(self):
        (self.tmp / ".obsidian").mkdir()
        (self.tmp / ".git").mkdir()
        said = self.run_it("new", self.tmp / "Notes" / "CV")[1]
        self.assertIn("is an Obsidian vault too", said)
        self.assertIn("never push it anywhere public", said)


if __name__ == "__main__":
    unittest.main()
