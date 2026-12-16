"""REM01 regression and negative tests; run with the existing unittest suite."""
import copy
import unittest

import catalog
from category_db import load
from validation import validate_observed, validate_editorial


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.profiles = catalog.read("book_profiles.json")
        self.mappings = catalog.read("book_mappings.json")

    def test_baseline(self):
        self.assertIs(validate_observed(self.data), self.data)
        self.assertIs(validate_editorial(self.profiles, self.mappings, self.data), self.mappings)
        self.assertEqual(len(self.data["categories"]), 43)
        self.assertEqual(len(self.data["verification_queue"]), 6)
        self.assertEqual(len(self.data["resolved_queue"]), 3)

    def test_invalid_category_fields(self):
        changes = (
            ("note", None), ("format", "audio"), ("marketplace", "example.com"),
            ("node_id", 123), ("id", ""), ("observed_on", "2026-02-30"),
            ("source_id", "missing"), ("source_id", "S06"),
            ("path", ["Business", "Truncated..."]),
            ("path", ["Business", "Truncated…"]),
            ("path", "Not an array"), ("path", ["One"]),
        )
        for field, value in changes:
            with self.subTest(field=field, value=value):
                data = copy.deepcopy(self.data)
                data["categories"][0][field] = value
                with self.assertRaises(ValueError):
                    validate_observed(data)

    def test_duplicate_categories_and_sources(self):
        for key in ("categories", "sources"):
            with self.subTest(key=key):
                data = copy.deepcopy(self.data)
                data[key].append(copy.deepcopy(data[key][0]))
                with self.assertRaises(ValueError):
                    validate_observed(data)

    def test_unknown_queue_source(self):
        self.data["verification_queue"][0]["source_id"] = "missing"
        with self.assertRaises(ValueError):
            validate_observed(self.data)

    def test_resolved_requires_observation(self):
        self.data["resolved_queue"][0]["path"] = ["Missing", "Path"]
        with self.assertRaises(ValueError):
            validate_observed(self.data)

    def test_branch_duplicate_child(self):
        branch = self.data["branch_observations"][0]
        branch["children"].append(branch["children"][0])
        with self.assertRaises(ValueError):
            validate_observed(self.data)

    def test_invalid_profile_score(self):
        profile = self.profiles["books"]["B002"]["paths"]
        profile[next(iter(profile))] = True
        with self.assertRaises(ValueError):
            validate_editorial(self.profiles, self.mappings, self.data)

    def test_invalid_override_source(self):
        overrides = self.profiles["books"]["B002"]["scoped_path_overrides"]["Amazon.com|kindle"]
        overrides["Missing > Path"] = "Other > Path"
        with self.assertRaises(ValueError):
            validate_editorial(self.profiles, self.mappings, self.data)

    def test_mapping_bad_source(self):
        self.mappings["records"][0]["source_id"] = "missing"
        with self.assertRaises(ValueError):
            validate_editorial(self.profiles, self.mappings, self.data)

    def test_mapping_bad_book(self):
        self.mappings["records"][0]["book"] = "B999"
        with self.assertRaises(ValueError):
            validate_editorial(self.profiles, self.mappings, self.data)

    def test_title_evidence_not_picker_evidence(self):
        self.mappings["records"][0]["source_id"] = "S06"
        with self.assertRaises(ValueError):
            validate_editorial(self.profiles, self.mappings, self.data)

    def test_selection_group_limit(self):
        extra = copy.deepcopy(self.mappings["records"][-1])
        taken = {tuple(r["path"]) for r in self.mappings["records"] if r.get("selection_group") == extra["selection_group"]}
        extra["path"] = next(r["path"] for r in self.data["categories"] if tuple(r["path"]) not in taken)
        self.mappings["records"].append(extra)
        with self.assertRaises(ValueError):
            validate_editorial(self.profiles, self.mappings, self.data)

    def test_pending_source_not_certified(self):
        sources = {s["id"]: s for s in self.data["sources"]}
        self.assertEqual(sources["S06"]["verification_status"], "pending_original_review")
        self.assertFalse(any(r["source_id"] == "S06" for r in self.data["categories"]))


if __name__ == "__main__":
    unittest.main()
