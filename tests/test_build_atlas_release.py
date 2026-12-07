import unittest
import json
import tempfile
from pathlib import Path
from pipelines.analytics.build_atlas_release import build_atlas_release, write_release


class AtlasReleaseBuilderTests(unittest.TestCase):
    def test_builds_release_scoped_citation_intelligence(self):
        release = build_atlas_release({"synthetic": True, "works": [
            {"work_id": "citer", "publication_year": 2020, "primary_topic": "Alpha", "field": "Physics", "referenced_works": ["target"]},
            {"work_id": "target", "publication_year": 2019, "primary_topic": "Beta", "field": "Biology", "referenced_works": []},
        ]})
        self.assertEqual(release["citation_intelligence"]["coverage"]["observed_within_release_edges"], 1)
        citer = next(work for work in release["works"] if work["id"] == "citer")
        self.assertEqual(citer["citation_metrics"]["observed_incoming_edges"], 0)
        self.assertEqual(release["citation_intelligence"]["citation_flows"][0]["source_field"], "Physics")
        beta_activity = next(row for row in release["citation_intelligence"]["attention_gap"]
                             if row["topic"] == "Beta" and row["year"] == 2020)
        self.assertEqual(beta_activity["observed_incoming_citations"], 1)

    def test_builds_yearly_counts_and_release_relative_shares(self):
        source = {"release_id": "bounded-test", "source": "OpenAlex Works API", "synthetic": False,
                  "works": [
                      {"work_id": "w1", "title": "A", "publication_year": 2020, "primary_topic": "Alpha", "field": "Computer science", "cited_by_count": 3},
                      {"work_id": "w2", "title": "B", "publication_year": 2020, "primary_topic": "Alpha", "field": "Computer science", "cited_by_count": 1},
                      {"work_id": "w3", "title": "C", "publication_year": 2021, "primary_topic": "Beta", "field": "Physics", "cited_by_count": None},
                      {"work_id": "w4", "title": "D", "publication_year": 2021, "primary_topic": "Alpha", "field": "Computer science", "cited_by_count": 0},
                  ]}
        release = build_atlas_release(source)
        alpha = next(t for t in release["topics"] if t["name"] == "Alpha")
        self.assertEqual(alpha["papers"], 3)
        self.assertAlmostEqual(alpha["share"], 0.75)
        self.assertEqual(alpha["history"], [
            {"year": 2020, "papers": 2, "release_share": 1.0},
            {"year": 2021, "papers": 1, "release_share": 0.5},
        ])
        self.assertAlmostEqual(alpha["growth"], -0.5)
        self.assertIn("not a representative sample", release["notice"])

    def test_duplicate_ids_and_missingness_are_reported(self):
        release = build_atlas_release({"synthetic": True, "works": [
            {"work_id": "same", "publication_year": None, "primary_topic": "T", "field": "Unknown"},
            {"work_id": "same", "publication_year": 2022, "primary_topic": "Other", "field": "Physics"},
            {"work_id": "next", "publication_year": 2023, "primary_topic": None},
        ]})
        self.assertEqual(release["coverage"]["works"], 2)
        self.assertEqual(release["quality"]["duplicate_work_ids_skipped"], 1)
        self.assertEqual(release["quality"]["publication_year_coverage"], 0.5)
        self.assertEqual(release["quality"]["primary_topic_coverage"], 0.5)
        self.assertIn("Synthetic", release["notice"])

    def test_conflicting_primary_topic_fields_are_reported(self):
        release = build_atlas_release({"synthetic": True, "works": [
            {"work_id": "a", "primary_topic": "Topic", "field": "Biology"},
            {"work_id": "b", "primary_topic": "Topic", "field": "Physics"},
        ]})
        self.assertEqual(release["quality"]["topic_field_conflicts"], 1)

    def test_writes_manifest_and_refuses_to_replace_release(self):
        source = {"release_id": "fixture", "synthetic": True, "works": []}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_path, output_path = root / "source.json", root / "atlas.json"
            source_path.write_text(json.dumps(source))
            release = write_release(source_path, output_path)
            manifest_path = output_path.with_suffix(".json.manifest.json")
            self.assertTrue(manifest_path.exists())
            self.assertEqual(json.loads(output_path.read_text())["release_id"], release["release_id"])
            with self.assertRaises(FileExistsError):
                write_release(source_path, output_path)


if __name__ == "__main__":
    unittest.main()
