import unittest

from pipelines.analytics.citation_intelligence import compute_citation_intelligence


class CitationIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.works = [
            {"work_id": "a", "publication_year": 2020, "field": "Physics", "primary_topic": "Alpha", "referenced_works": ["b", "b", "outside"]},
            {"work_id": "b", "publication_year": 2019, "field": "Biology", "primary_topic": "Beta", "referenced_works": []},
            {"work_id": "c", "publication_year": 2021, "field": "Physics", "primary_topic": "Alpha", "referenced_works": ["b"]},
            {"work_id": "d", "publication_year": 2020, "field": "Physics", "primary_topic": "Alpha", "referenced_works": []},
        ]

    def test_edges_deduplicate_and_external_targets_are_coverage_only(self):
        result = compute_citation_intelligence(self.works, 2025)
        self.assertEqual(result["coverage"]["observed_within_release_edges"], 2)
        self.assertEqual(result["coverage"]["references_outside_release"], 1)
        self.assertEqual(result["works"]["b"]["observed_incoming_edges"], 2)
        self.assertEqual(result["citation_flows"][0]["observed_reference_edges"], 2)

    def test_windows_require_complete_year_and_normalize_within_year_and_field(self):
        result = compute_citation_intelligence(self.works, 2025)
        self.assertTrue(result["works"]["b"]["window_citations"]["1"]["eligible"])
        self.assertEqual(result["works"]["b"]["window_citations"]["1"]["count"], 1)
        self.assertFalse(result["works"]["a"]["window_citations"]["5"]["eligible"])
        self.assertIsNone(result["works"]["a"]["window_citations"]["5"]["count"])
        self.assertEqual(result["works"]["b"]["window_citations"]["1"]["field_year_normalized"], 1)

    def test_each_window_has_independent_eligibility(self):
        result = compute_citation_intelligence(self.works, 2024)
        self.assertTrue(result["works"]["a"]["window_citations"]["1"]["eligible"])
        self.assertTrue(result["works"]["a"]["window_citations"]["3"]["eligible"])
        self.assertFalse(result["works"]["a"]["window_citations"]["5"]["eligible"])

    def test_attention_gap_never_uses_lifetime_counts(self):
        data = [dict(work, cited_by_count=99999) for work in self.works]
        result = compute_citation_intelligence(data, 2025)
        alpha_2021 = next(row for row in result["attention_gap"] if row["topic"] == "Alpha" and row["year"] == 2021)
        self.assertEqual(alpha_2021["observed_incoming_citations"], 0)
        self.assertEqual(alpha_2021["publication_growth"], -0.5)
        self.assertIsNone(alpha_2021["citation_activity_growth"])
        self.assertIsNone(alpha_2021["growth_gap"])


if __name__ == "__main__":
    unittest.main()
