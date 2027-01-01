"""The repository keeps its own rules: limits, links, versions, and instructions that match the scripts."""
import csv
import io
import json
import re
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from helpers import REPO, SCRIPTS, SKILL, STARTER, VaultCase, make_vault, notes
import ats_check
import copy_sources
import inventory
import scan_jobs
import vault_check

sys.path.insert(0, str(REPO / "tools"))
import package_skill  # noqa: E402

INSTRUCTIONS = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]
PAGES = [*INSTRUCTIONS, REPO / "README.md", *sorted((REPO / "docs").glob("*.md")), *sorted((REPO / "examples").rglob("*.md"))]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def blocks(path: Path, language: str = "") -> list[str]:
    """The code blocks of a page, without the spaces a list puts before them."""
    found = re.findall(rf"^( *)```{language}\n(.*?)^ *```$", read(path), re.M | re.S)
    return ["".join(line.removeprefix(pad) for line in text.splitlines(True)) for pad, text in found]


class TheSkillFile(unittest.TestCase):
    def setUp(self):
        self.fields, self.body = notes.read_note(SKILL / "SKILL.md")

    def test_it_keeps_to_the_limits_for_uploading(self):
        self.assertLessEqual(set(self.fields), {"name", "description", "license", "compatibility", "metadata", "allowed-tools"})
        self.assertEqual(self.fields["name"], SKILL.name)
        self.assertRegex(self.fields["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(self.fields["description"]), 1024)
        self.assertNotRegex(self.fields["description"], "[<>]")
        self.assertLessEqual(len(self.fields["compatibility"]), 500)
        self.assertLess(len(read(SKILL / "SKILL.md").splitlines()), 500)
        self.assertEqual([p for p in SKILL.rglob("SKILL.md")], [SKILL / "SKILL.md"])

    def test_every_routine_is_reached_from_it(self):
        for path in (SKILL / "references").glob("*.md"):
            self.assertIn(f"](references/{path.name})", self.body)


class Pages(unittest.TestCase):
    def test_links_between_files_lead_somewhere(self):
        for page in PAGES:
            for link in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"```.*?```", "", read(page), flags=re.S)):
                if re.match(r"[a-z]+:", link):
                    self.assertTrue(link.startswith("https://"), f"{page.name}: {link}")
                else:
                    with self.subTest(page=page.name, link=link):
                        self.assertTrue((page.parent / link.split("#")[0]).exists())

    def test_the_owner_is_never_he_or_she(self):
        for page in INSTRUCTIONS:
            with self.subTest(page.name):
                self.assertEqual(re.findall(r"\b(?:he|she|his|him|hers|her)\b", read(page), re.I), [])

    def test_the_version_is_the_same_everywhere(self):
        version = make_vault.version_of()
        self.assertEqual(notes.read_note(SKILL / "SKILL.md")[0]["metadata"]["version"], version)
        self.assertEqual(json.loads(read(REPO / ".claude-plugin/plugin.json"))["version"], version)
        self.assertEqual(re.search(r"^## (\S+)", read(REPO / "CHANGELOG.md"), re.M).group(1), version)

    def test_the_plugin_and_the_marketplace_have_one_name(self):
        plugin, market = (json.loads(read(REPO / f".claude-plugin/{n}.json")) for n in ("plugin", "marketplace"))
        self.assertEqual([plugin["name"]], [p["name"] for p in market["plugins"]])
        self.assertIn(f"claude plugin install {plugin['name']}@{market['name']}", read(REPO / "README.md"))


class InstructionsMatchTheScripts(VaultCase):
    def test_every_command_names_a_script_and_options_that_exist(self):
        seen = set()
        for page in [*INSTRUCTIONS, *STARTER.rglob("*.md"), *(STARTER / "_system").rglob("*.yaml"), *SCRIPTS.glob("*.py")]:
            for line in read(page).splitlines():
                for m in re.finditer(r"(\w+\.py)((?:[^`|\n]|(?<=\\)\|)*)", line):
                    path = next((p for p in (SCRIPTS / m.group(1), SKILL / "scripts" / m.group(1)) if p.is_file()), None)
                    with self.subTest(page=page.name, line=line.strip()[:90]):
                        self.assertIsNotNone(path)
                        for option in re.findall(r"(?<![\w-])--[a-z-]+", m.group(2)):
                            self.assertIn(f'"{option}"', read(path))
                    seen.add(m.group(1))
        self.assertGreaterEqual(seen, {"make_vault.py", *(p.name for p in SCRIPTS.glob("*.py"))} - {"extract_text.py"})

    def test_every_script_explains_itself(self):
        for path in [*SCRIPTS.glob("*.py"), SKILL / "scripts/make_vault.py"]:
            with self.subTest(path.name):
                done = subprocess.run([sys.executable, str(path), "--help"], capture_output=True, text=True, encoding="utf-8", timeout=60)
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertIn(path.name, done.stdout)
        self.assertEqual(list(SCRIPTS.glob("__pycache__")), [])

    def test_checks_that_are_named_exist_and_all_are_explained(self):
        for page in INSTRUCTIONS:
            for names in re.findall(r"vault_check\.py ([a-z ]+)", read(page)):
                for name in names.split():
                    self.assertIn(name, [*vault_check.CHECKS, "lint"], page.name)
        table = re.findall(r"^\| ((?:`\w+`(?:, )?)+) \|", read(SKILL / "references/checks.md"), re.M)
        self.assertEqual(sorted(re.findall(r"`(\w+)`", " ".join(table))), sorted(vault_check.CHECKS))

    def test_the_job_scan_page_shows_every_kind_of_site(self):
        rows = dict(re.findall(r"^ *\| `(\w+)` \| (.+) \|$", read(SKILL / "references/job-scan.md"), re.M))
        rows.pop("board")                                           # the heading of the table
        self.assertEqual(sorted(rows), sorted(scan_jobs.READERS))
        for name, address in rows.items():
            for link in re.findall(r"`(https://[^`]+)`", address):
                self.assertTrue(link.startswith("https://") and "example" in link.lower() or name in ("un", "reliefweb"), link)

    def test_the_example_employers_and_lead_are_what_the_scan_reads(self):
        page = SKILL / "references/job-scan.md"
        table, = [b for b in blocks(page) if b.startswith("employer,")]
        firms = [r for r in csv.DictReader(io.StringIO(table))]
        self.assertEqual(table.splitlines()[0], read(STARTER / "_system/scan/employers.csv").strip())
        self.assertTrue(all(r["board"] in scan_jobs.READERS for r in firms))
        lead, = [scan_jobs.read_leads(b) for b in blocks(page) if "**River Scientist" in b]
        self.assertEqual((lead[0].name, lead[0].closes, len(lead[0].links)), ("River Scientist, Marlow Vale Rivers Agency", ["2027-01-29"], 1))
        self.assertEqual(scan_jobs.read_leads(read(STARTER / "Job leads.md")), [])

    def test_the_folders_for_papers_agree(self):
        self.assertEqual(set(copy_sources.RANKS), set(inventory.FOLDER.values()))
        self.assertEqual(copy_sources.RANKS, vault_check.RAW_RANK)
        self.assertEqual({f"raw/{f}" for f in copy_sources.RANKS} | {"raw/inbox"}, {d for d in vault_check.REQUIRED_DIRS if d.startswith("raw/")})
        page = read(SKILL / "references/evidence.md")
        for folder, rank in copy_sources.RANKS.items():
            self.assertRegex(page, rf"(?m)^\| {rank} \|.*`raw/{folder}`")

    def test_statuses_and_types_are_explained(self):
        page, schema = read(SKILL / "references/evidence.md"), notes.load_schema(STARTER)
        for status in schema["status"]:
            self.assertIn(f"| `{status}` |", page)
        for kind in set(schema["types"]) - {"profile", "referees", "application"}:
            self.assertIn(f"| `{kind}` |", page)

    def test_the_example_cv_passes_the_cv_check(self):
        cv, = [b for b in blocks(SKILL / "references/cvs-and-letters.md") if "type: cv" in b]
        self.assertEqual(ats_check.check_markdown(cv, notes.load_settings(self.root)), [])
        self.assertEqual(ats_check.check_markdown(read(REPO / "examples/robin-ashdown/Robin Ashdown - CV.md"), notes.load_settings(self.root)), [])

    def test_the_example_note_can_be_written(self):
        code, = blocks(SKILL / "references/evidence.md", "python")
        code = code.replace('"_system/scripts"', repr(str(SCRIPTS))).replace('Path("wiki/', f'Path({str(self.root)!r} + "/wiki/')
        exec(compile(code, "evidence.md", "exec"), {})
        self.assertEqual(vault_check.check_notes(self.root), [])
        self.assertIn("leads nowhere", vault_check.check_evidence(self.root)[0])

    def test_templates_have_every_field_of_their_type(self):
        schema = notes.load_schema(STARTER)
        kinds = set()
        for path in (STARTER / "_system/templates").glob("*.md"):
            fields = notes.yaml.safe_load(notes.FRONT.match(read(path).replace("{{date}}", "2027-01-02")).group(1))
            fields = {k: notes._plain(v) for k, v in fields.items()}
            kinds.add(fields["type"])
            if fields["type"] in schema["evidence_required"]:
                fields["evidence"] = ["[[x]]"]
            with self.subTest(path.name):
                self.assertEqual(notes.validate(fields, schema), [])
        self.assertEqual(kinds, set(schema["types"]) - {"profile", "referees"})


class ThePack(VaultCase):
    def test_the_one_in_the_repository_is_up_to_date(self):
        def content(path):
            with zipfile.ZipFile(path) as z:
                return {name: z.read(name) for name in z.namelist()}
        there, now = REPO / "cv-vault.skill", content(package_skill.package(self.tmp / "cv-vault.skill"))
        self.assertTrue(there.is_file())
        self.assertEqual([n for n in {*content(there), *now} if content(there).get(n) != now.get(n)], [], "run: python3 tools/package_skill.py")

    def test_it_holds_one_folder_with_one_skill_file(self):
        with zipfile.ZipFile(package_skill.package(self.tmp / "cv-vault.skill")) as z:
            names, size = z.namelist(), sum(i.file_size for i in z.infolist())
        self.assertEqual({n.split("/")[0] for n in names}, {"cv-vault"})
        self.assertEqual([n for n in names if n.endswith("SKILL.md")], ["cv-vault/SKILL.md"])
        self.assertIn("cv-vault/assets/vault/_system/templates/CV reference.docx", names)
        self.assertIn("cv-vault/LICENSE", names)
        self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])
        self.assertLess(size, 30_000_000)


if __name__ == "__main__":
    unittest.main()
