import unittest

from pipelines.analytics.concept_adoption import extract_concept_adoption, reconstruct_abstract


def work(work_id, title, year, field, abstract, references=None):
    index = {}
    for position, token in enumerate(abstract.split()):
        index.setdefault(token, []).append(position)
    return {"work_id": work_id, "title": title, "publication_year": year,
            "field": field, "abstract_inverted_index": index,
            "referenced_works": references or []}


class ConceptAdoptionTests(unittest.TestCase):
    def setUp(self):
        self.works = [
            work("w1", "Sensing in computing", 2020, "Computer science",
                 "quantum sensing machine learning methods", ["w3", "w6", "outside"]),
            work("w2", "Sensing systems", 2021, "Computer science",
                 "quantum sensing machine learning systems"),
            work("w3", "Biological sensing", 2020, "Biology",
                 "quantum sensing machine learning research", ["w2"]),
            work("w4", "Learning in biology", 2021, "Biology",
                 "quantum sensing machine learning analysis"),
            work("w5", "Instrument calibration", 2020, "Computer science",
                 "instrument calibration response"),
            work("partial", "Partial year", 2022, "Physics",
                 "quantum sensing machine learning"),
            {"work_id": "w6", "title": "No abstract target", "publication_year": 2019,
             "field": "Chemistry", "referenced_works": []},
        ]

    def test_reconstructs_abstract_positions_in_order(self):
        self.assertEqual(reconstruct_abstract({"second": [1], "first": [0]}), "first second")
        self.assertIsNone(reconstruct_abstract(None))

    def test_documented_thresholds_and_complete_years_control_concept_eligibility(self):
        concepts, coverage = extract_concept_adoption(self.works, as_of_year=2022)
        labels = {concept["label"] for concept in concepts}

        self.assertIn("quantum sensing", labels)
        self.assertIn("machine learning", labels)
        self.assertNotIn("instrument calibration", labels)
        self.assertNotIn("quantum sensing machine", labels)
        self.assertEqual(coverage["thresholds"], {
            "minimum_documents": 2, "minimum_fields": 2,
            "minimum_complete_years": 2, "maximum_concepts": 500,
        })
        concept = next(item for item in concepts if item["label"] == "quantum sensing")
        self.assertEqual(concept["documents"], 4)
        self.assertEqual(concept["year_range"], [2020, 2021])

    def test_adoption_uses_same_field_year_abstract_cohort_and_keeps_evidence(self):
        concepts, _ = extract_concept_adoption(self.works, as_of_year=2022)
        concept = next(item for item in concepts if item["label"] == "quantum sensing")
        cs_2020 = next(row for row in concept["adoption"]
                       if row["field"] == "Computer science" and row["year"] == 2020)

        self.assertEqual(cs_2020["works"], 1)
        self.assertEqual(cs_2020["cohort_works"], 2)
        self.assertEqual(cs_2020["share"], 0.5)
        self.assertEqual({item["field"] for item in concept["representative_works"]},
                         {"Computer science", "Biology"})
        self.assertTrue(all(item["title"] for item in concept["representative_works"]))

    def test_observed_reference_flows_and_inferred_comentions_are_separate(self):
        concepts, _ = extract_concept_adoption(self.works, as_of_year=2022)
        concept = next(item for item in concepts if item["label"] == "quantum sensing")

        self.assertEqual(concept["citation_flows"], [{
            "source_field": "Biology", "target_field": "Computer science",
            "observed_reference_edges": 1, "source_works": 1, "target_works": 1,
        }, {
            "source_field": "Computer science", "target_field": "Biology",
            "observed_reference_edges": 1, "source_works": 1, "target_works": 1,
        }, {
            "source_field": "Computer science", "target_field": "Chemistry",
            "observed_reference_edges": 1, "source_works": 1, "target_works": 1,
        }])
        self.assertEqual(len(concept["citation_flows"]), 3)
        # Source and target evidence includes works without abstracts when they are in the release.
        self.assertIn({
            "source_field": "Computer science", "target_field": "Biology",
            "observed_reference_edges": 1, "source_works": 1, "target_works": 1,
        }, concept["citation_flows"])
        related = next(item for item in concept["related_concepts"]
                       if item["concept"] == "machine learning")
        self.assertEqual(related["shared_abstracts"], 4)
        self.assertEqual(related["relationship_type"], "inferred_abstract_co-mention")

    def test_no_abstract_evidence_returns_explicit_zero_coverage(self):
        concepts, coverage = extract_concept_adoption([
            {"work_id": "w1", "publication_year": 2020, "field": "Physics"},
        ], as_of_year=2022)
        self.assertEqual(concepts, [])
        self.assertEqual(coverage["abstracts_available"], 0)
        self.assertEqual(coverage["concepts_retained"], 0)


if __name__ == "__main__":
    unittest.main()
