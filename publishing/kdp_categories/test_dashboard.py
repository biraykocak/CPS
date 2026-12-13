import json
import unittest
import catalog
import dashboard

class DashboardTests(unittest.TestCase):
    def test_seed_scopes(self):
        data = dashboard.payload(catalog.read("historical_reference.json"))
        self.assertEqual(data["historical_count"], 57)
        self.assertEqual(data["observed_count"], 43)
        self.assertEqual(sum(r["status"] == "picker_observed" for r in data["scopes"]["Amazon.com|kindle"]), 43)
        self.assertTrue(all(r["status"] != "picker_observed" for r in data["scopes"]["Amazon.com|paperback"]))
        self.assertEqual(len(catalog.recommend(data["scopes"]["Amazon.com|kindle"], catalog.profile_paths(data["profiles"]["B002"], "Amazon.com", "kindle"))), 6)

    def test_provisional_profiles(self):
        data = dashboard.payload(catalog.read("historical_reference.json"))
        for book in ("B003", "B004"):
            profile = data["profiles"][book]
            self.assertEqual(profile["status"], "provisional_subject_profile")
            rows = catalog.recommend(data["scopes"]["Amazon.com|kindle"], catalog.profile_paths(profile, "Amazon.com", "kindle"))
            self.assertEqual(len(rows), 5)
            self.assertTrue(all(r["path"][0] == "Business & Money" for _, r in rows))

    def test_script_escape(self):
        value = {"x": "</script><script>alert(1)</script>&"}
        out = dashboard.render(value, dashboard.MARKER)
        self.assertNotIn("<", out)
        self.assertEqual(json.loads(out), value)

    def test_template_marker(self):
        with self.assertRaises(ValueError):
            dashboard.render({}, "no marker")

if __name__ == "__main__":
    unittest.main()
