import unittest

from pipelines.analytics.trend_metrics import compute_trend_metrics, evaluate_forward_signal


class TrendMetricRegressionTests(unittest.TestCase):
    def test_excludes_partial_year_and_preserves_missing_years(self):
        works = [
            {"publication_year": 2020, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2020, "primary_topic": "Beta", "field": "Physics"},
            {"publication_year": 2022, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2022, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2023, "primary_topic": "Beta", "field": "Biology"},
        ]
        result = compute_trend_metrics(works, as_of_year=2023)

        self.assertEqual([row["year"] for row in result["Alpha"]["history"]], [2020, 2022])
        self.assertEqual([row["release_share"] for row in result["Alpha"]["history"]], [0.5, 1.0])
        self.assertEqual(result["Alpha"]["growth"], 1.0)
        self.assertNotIn(2021, [row["year"] for row in result["Alpha"]["history"]])

    def test_age_matched_and_field_shares_use_their_documented_denominators(self):
        works = [
            {"publication_year": 2019, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2019, "primary_topic": "Beta", "field": "Physics"},
            {"publication_year": 2020, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2021, "primary_topic": "Beta", "field": "Biology"},
            {"publication_year": 2021, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2022, "primary_topic": "Alpha", "field": "Physics"},
            {"publication_year": 2023, "primary_topic": "Alpha", "field": "Physics"},
        ]
        alpha = compute_trend_metrics(works, as_of_year=2024)["Alpha"]

        self.assertEqual(alpha["cohort_year_range"], [2019, 2023])
        self.assertAlmostEqual(alpha["age_matched_share"], 5 / 7)
        self.assertAlmostEqual(alpha["field_normalized_share"], (0.5 + 1 + 1 + 1 + 1) / 5)

    def test_temporal_holdout_is_independent_of_partial_year_and_requires_two_pairs(self):
        works = [
            {"publication_year": year, "primary_topic": topic, "field": "Physics"}
            for year, topic in [(2020, "A"), (2020, "B"), (2021, "A"),
                                (2022, "A"), (2022, "B"), (2023, "A"),
                                (2023, "B"), (2024, "A")]
        ]
        trends = compute_trend_metrics(works, as_of_year=2024)
        result = evaluate_forward_signal(works, trends)

        self.assertEqual(result["observations"], 2)
        self.assertEqual(result["horizon_years"], 1)
        self.assertIn("not a forecast guarantee", result["note"])
        self.assertNotIn(2024, [row["year"] for row in trends["A"]["history"]])

    def test_empty_and_insufficient_data_remain_unknown(self):
        self.assertEqual(compute_trend_metrics([], as_of_year=2024), {})
        result = evaluate_forward_signal([], {"A": {"history": [
            {"year": 2020, "release_share": 0.2},
            {"year": 2021, "release_share": 0.3},
            {"year": 2022, "release_share": 0.4},
        ]}})
        self.assertIsNone(result["rank_correlation"])
        self.assertIsNone(result["positive_growth_precision"])


if __name__ == "__main__":
    unittest.main()
