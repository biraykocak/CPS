"""REM03 policy regression tests."""
import copy
import tempfile
import unittest
from pathlib import Path

import catalog
import category_db
import dashboard
from policy import fold, fold_table, match_row, missing_paths, query_text, resolve_paths, row_key


class PolicyTests(unittest.TestCase):
    def test_identity_override(self):
        profile = {"paths": {"A > B": 3}, "scoped_path_overrides": {"Amazon.com|kindle": {"A > B": "A > B"}}}
        self.assertEqual(resolve_paths(profile, "Amazon.com", "kindle"), {"A > B": 3})

    def test_collision_rejected(self):
        profile = {"paths": {"A > B": 3, "A > C": 2}, "scoped_path_overrides": {"Amazon.com|kindle": {"A > B": "A > C"}}}
        with self.assertRaises(ValueError):
            resolve_paths(profile, "Amazon.com", "kindle")

    def test_simultaneous_swap(self):
        profile = {"paths": {"A > B": 3, "A > C": 2}, "scoped_path_overrides": {"Amazon.com|kindle": {"A > B": "A > C", "A > C": "A > B"}}}
        self.assertEqual(resolve_paths(profile, "Amazon.com", "kindle"), {"A > C": 3, "A > B": 2})
        self.assertEqual(resolve_paths(profile, "Amazon.com", "paperback"), profile["paths"])

    def test_unknown_override(self):
        profile = {"paths": {"A > B": 3}, "scoped_path_overrides": {"Amazon.com|kindle": {"X > Y": "A > B"}}}
        with self.assertRaises(ValueError):
            resolve_paths(profile, "Amazon.com", "kindle")

    def test_unicode_and_id_search(self):
        row = {"path": ["Books", "Straße"], "reference_ids": ["AbC123"], "observed_id": "XyZ", "status": "picker_observed"}
        for query in (" STRASSE ", "abc123", "xyz", ""):
            with self.subTest(query=query):
                self.assertTrue(match_row(row, query_text(query)))
        self.assertFalse(match_row(row, query_text("missing")))

    def test_fold_table_matches_python(self):
        table = fold_table()
        for sample in ("Straße", "İstanbul", "Σςσ", "𐐀", "ABC", "ﬃ"):
            self.assertEqual("".join(table.get(c, c) for c in sample), fold(sample))

    def test_path_order_and_observed_priority(self):
        def row(path, status):
            return {"path": path, "status": status}
        rows = [row(["A", "𐐀"], "picker_observed"), row(["A", "Ｚ"], "picker_observed"),
                row(["A", "A"], "historical_reference_scope_unknown")]
        self.assertEqual([r["path"][1] for r in sorted(rows, key=row_key)], ["Ｚ", "𐐀", "A"])

    def test_missing_paths_reported(self):
        self.assertEqual(missing_paths([{"path": ["A", "B"]}], {"A > B": 2, "A > C": 1}), ["A > C"])

    def test_dashboard_effective_profiles(self):
        data = dashboard.payload(catalog.read("historical_reference.json"))
        for scope, profiles in data["effective_profiles"].items():
            market, fmt = scope.split("|")
            for book, paths in profiles.items():
                self.assertEqual(paths, resolve_paths(data["profiles"][book], market, fmt))
                self.assertEqual(data["profile_warnings"][scope][book], missing_paths(data["scopes"][scope], paths))

    def test_sqlite_unicode_and_id_search(self):
        data = copy.deepcopy(category_db.load())
        synthetic = copy.deepcopy(data["categories"][0])
        synthetic.update(id="TEST-UNICODE-001", path=["Business", "Straße"], node_id="AbC123")
        data["categories"].append(synthetic)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.sqlite3"
            category_db.build(data, db)
            self.assertEqual(category_db.search(db, " STRASSE ")[0][0], "Business > Straße")
            self.assertEqual(category_db.search(db, "abc123")[0][2], "AbC123")


if __name__ == "__main__":
    unittest.main()
