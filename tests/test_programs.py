"""programs.py: finding the free programs, wherever they were installed."""
import contextlib
import io
import os
import unittest
from unittest import mock

from helpers import VaultCase
import programs


class Programs(VaultCase):
    def install(self, *names):
        """Put programs in a folder that this terminal's path doesn't have."""
        folder = self.tmp / "new programs"
        folder.mkdir(exist_ok=True)
        for name in names:
            path = folder / (f"{name}.exe" if os.name == "nt" else name)
            path.write_text("#!/bin/sh\n", encoding="utf-8")
            path.chmod(0o755)
        return mock.patch.object(programs, "_newest_path", lambda: str(folder))

    def test_a_program_installed_after_the_terminal_was_opened(self):
        self.assertIsNone(programs.find("cv-vault-test-program"))
        with self.install("cv-vault-test-program"):
            self.assertIn("new programs", programs.find("cv-vault-test-program"))

    def test_the_newest_path_is_text_on_every_computer(self):
        self.assertIsInstance(programs._newest_path(), str)
        if os.name == "nt":
            self.assertIn("system32", programs._newest_path().lower())

    def test_poppler_is_there_only_when_all_its_parts_are(self):
        """Git for Windows brings pdftotext, and neither pdftoppm nor pdfinfo."""
        def only(*names):
            return mock.patch.object(programs, "find", lambda name: name if name in names else None)
        with only("pdftotext", "pandoc", "soffice", "tesseract"):
            self.assertTrue(programs.missing("pdftotext"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(programs.main([]), 0)
            self.assertRegex(out.getvalue(), r"(?m)^poppler: MISSING\..*winget install oschwartz10612\.Poppler$")
            self.assertIn("pandoc: here\n", out.getvalue())
        with only("pdftotext", "pdftoppm", "pdfinfo"):
            self.assertFalse(programs.missing("pdftotext"))


if __name__ == "__main__":
    unittest.main()
