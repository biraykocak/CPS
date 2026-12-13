import unittest
import catalog

class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.ref = catalog.read("historical_reference.json")

    def test_seed(self):
        self.assertEqual(catalog.validate_reference(self.ref), 57)

    def test_observed_not_overwritten(self):
        rows = catalog.catalogue(self.ref, "Amazon.com", "kindle")
        r = next(r for r in rows if r["path"] == ["Business & Money", "Industries", "Transportation"])
        self.assertEqual(r["status"], "picker_observed")
        self.assertIsNone(r["observed_id"])
        self.assertIn("271576011", r["reference_ids"])

    def test_unknown_format(self):
        rows = catalog.catalogue(self.ref, "Amazon.com", "paperback")
        self.assertTrue(all(r["status"] == "historical_reference_scope_unknown" for r in rows))

    def test_b002(self):
        rows = catalog.catalogue(self.ref, "Amazon.com", "kindle")
        terms = catalog.profile_paths(catalog.read("book_profiles.json")["books"]["B002"], "Amazon.com", "kindle")
        ranked = catalog.recommend(rows, terms)
        self.assertEqual(ranked[0][1]["path"][-1], "Operations Research")
        self.assertEqual({r["path"][-1] for _, r in ranked[:3]},
                         {"Operations Research", "Production & Operations", "Management Science"})

    def test_live_operations_research_path(self):
        profile = catalog.read("book_profiles.json")["books"]["B002"]
        rows = catalog.catalogue(self.ref, "Amazon.com", "kindle")
        ranked = catalog.recommend(rows, catalog.profile_paths(profile, "Amazon.com", "kindle"))
        self.assertEqual(ranked[0][1]["path"], ["Business & Money", "Management & Leadership", "Operations Research"])
        self.assertTrue(all(r["status"] == "picker_observed" for _, r in ranked[:3]))
        other = catalog.profile_paths(profile, "Amazon.com", "paperback")
        self.assertIn("Business & Money > Processes & Infrastructure > Operations Research", other)

    def test_full_path_disambiguation(self):
        rows = catalog.catalogue(self.ref, "Amazon.com", "kindle")
        for path in [
            ["Antiques & Collectibles", "Transportation"],
            ["Engineering & Transportation", "Engineering", "Civil & Environmental", "Transportation"],
            ["Medical Books", "Medicine", "Transportation"],
            ["Science & Math", "Operations Research"],
        ]:
            rows.append({"path": path, "status": "historical_reference_scope_unknown",
                         "reference_ids": ["999"], "observed_id": None})
        profiles = catalog.read("book_profiles.json")["books"]
        for book in ("B001", "B002"):
            ranked = catalog.recommend(rows, catalog.profile_paths(profiles[book], "Amazon.com", "kindle"))
            self.assertTrue(ranked)
            self.assertTrue(all(r["path"][0] == "Business & Money" for _, r in ranked))
        self.assertEqual(len(catalog.recommend(rows, catalog.profile_paths(profiles["B002"], "Amazon.com", "kindle"))), 6)

if __name__ == "__main__":
    unittest.main()
