"""REM02 dashboard output protection tests."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard


class DashboardOutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.output = self.root / "result.html"
        self.reference = self.root / "reference.json"
        self.reference.write_text("{}", encoding="utf-8")
        self.html = "<!doctype html><title>CPS | KDP Category Explorer</title>"

    def test_create_and_replace_generated_output(self):
        dashboard.write_dashboard(self.output, self.html, self.reference)
        dashboard.write_dashboard(self.output, self.html + "updated", self.reference)
        self.assertEqual(self.output.read_text(encoding="utf-8"), self.html + "updated")

    def test_refuse_unrelated_html(self):
        self.output.write_text("<title>Other page</title>", encoding="utf-8")
        with self.assertRaises(ValueError):
            dashboard.write_dashboard(self.output, self.html, self.reference)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "<title>Other page</title>")

    def test_refuse_binary_html(self):
        self.output.write_bytes(b"\xff\xfe")
        with self.assertRaises(ValueError):
            dashboard.write_dashboard(self.output, self.html, self.reference)
        self.assertEqual(self.output.read_bytes(), b"\xff\xfe")

    def test_refuse_directory_and_protected_source(self):
        self.output.mkdir()
        for target in (self.output, self.reference):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    dashboard.write_dashboard(target, self.html, self.reference)
        self.assertEqual(self.reference.read_text(encoding="utf-8"), "{}")

    def test_failed_replace_preserves_existing_and_cleans_temp(self):
        dashboard.write_dashboard(self.output, self.html, self.reference)
        with patch.object(dashboard.os, "replace", side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                dashboard.write_dashboard(self.output, self.html + "new", self.reference)
        self.assertEqual(self.output.read_text(encoding="utf-8"), self.html)
        self.assertEqual(list(self.root.glob(".cps-dashboard-*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
