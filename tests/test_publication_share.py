import unittest
from pipelines.analytics.publication_share import publication_shares, relative_growth


class PublicationShareTests(unittest.TestCase):
    def test_topic_can_grow_in_count_while_declining_in_share(self):
        counts = {"topic": {2020: 10, 2021: 12}}
        totals = {2020: 100, 2021: 200}
        shares = publication_shares(counts, totals)["topic"]
        self.assertGreater(counts["topic"][2021], counts["topic"][2020])
        self.assertLess(shares[2021], shares[2020])
        self.assertAlmostEqual(relative_growth(shares, 2020, 2021), -0.4)

    def test_missing_and_zero_denominators_stay_unknown(self):
        result = publication_shares({"t": {2020: 3, 2021: None}}, {2020: 0})["t"]
        self.assertIsNone(result[2020]); self.assertIsNone(result[2021])

    def test_zero_baseline_growth_is_unknown(self):
        self.assertIsNone(relative_growth({2020: 0, 2021: .1}, 2020, 2021))


if __name__ == "__main__":
    unittest.main()
