"""What the tests share: where the skill is, and a fresh vault for each test."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "cv-vault"
STARTER = SKILL / "assets" / "vault"
SCRIPTS = STARTER / "_system" / "scripts"
sys.dont_write_bytecode = True
sys.path[:0] = [str(SCRIPTS), str(SKILL / "scripts")]

import make_vault  # noqa: E402
import notes  # noqa: E402
import programs  # noqa: E402

NAME = "Robin Ashdown"


def needs(*names: str):
    """Skip a test where a free program it uses isn't installed. With NO_SKIPS set, a missing program is an error."""
    missing = [n for n in names if not programs.find(n)]
    if missing and os.environ.get("NO_SKIPS"):
        raise SystemExit(f"missing: {', '.join(missing)}")
    return unittest.skipIf(missing, f"needs {', '.join(missing)}")


class VaultCase(unittest.TestCase):
    """A test with a new, empty vault in self.root, and scratch space in self.tmp."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "vault"
        make_vault.new(self.root, NAME)

    def put(self, rel: str, text="x") -> Path:
        """Write a file in the vault as it is."""
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text, encoding="utf-8")
        return path

    def setting(self, old: str, new: str) -> None:
        path = self.root / "_system" / "settings.yaml"
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def note(self, rel: str, fields: dict, body: str = "Text.\n", updated: str = "") -> Path:
        """Write a note through notes.py. `updated` sets the date of the last change."""
        path = self.root / rel
        notes.write_note(path, fields, body, root=self.root)
        if updated:
            text = path.read_text(encoding="utf-8")
            path.write_text("".join(f"updated: {updated}\n" if l.startswith("updated:") else l for l in text.splitlines(True)), encoding="utf-8")
        return path

    def role(self, name="Calderbrook Water - Water Quality Scientist", updated="", **more) -> Path:
        return self.note(f"wiki/roles/{name}.md", {
            "type": "role", "status": "to-confirm", "evidence": ["[[raw/cvs/CV 2023.docx]]"], "organisation": "[[Calderbrook Water]]",
            "title": "Water Quality Scientist", "start": "2019-03", "end": None, "location": "Eastmere", "basis": "full-time", **more}, updated=updated)

    def qualification(self, name="Eastmere First Aid - First Aid at Work", updated="", **more) -> Path:
        return self.note(f"wiki/qualifications/{name}.md", {
            "type": "qualification", "status": "to-confirm", "evidence": ["[[raw/certificates/First Aid at Work.pdf]]"], "kind": "certificate",
            "issuer": "[[Eastmere First Aid]]", "awarded": "2024-03-15", "expected": None, "expires": None, "hours": None, **more}, updated=updated)

    def skill(self, name="Trend analysis", **more) -> Path:
        return self.note(f"wiki/skills/{name}.md", {"type": "skill", "status": "to-confirm", "evidence": [], "category": "technical",
                                                    "level": "", **more}, f"{name}.\n")
