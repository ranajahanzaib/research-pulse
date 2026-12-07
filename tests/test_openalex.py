import io
import json
import tempfile
import unittest
import urllib.error
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from pathlib import Path

from pipelines.ingestion.openalex import fetch, normalize_doi, normalize_work


class OpenAlexIngestionTests(unittest.TestCase):
    def test_preserves_missingness_and_source_identifier(self):
        work = normalize_work({"id": "https://openalex.org/W1", "title": "A paper"})
        self.assertEqual(work["work_id"], "https://openalex.org/W1")
        self.assertIsNone(work["publication_year"])
        self.assertIsNone(work["cited_by_count"])
        self.assertEqual(work["provenance"]["source"], "OpenAlex")

    def test_normalizes_common_doi_forms(self):
        self.assertEqual(normalize_doi("https://doi.org/10.1000/ABC%2FDef"), "10.1000/abc/def")
        self.assertEqual(normalize_doi("doi:10.5555/Test."), "10.5555/test")
        self.assertIsNone(normalize_doi(None))

    @patch("pipelines.ingestion.openalex.urllib.request.urlopen")
    def test_request_is_bounded_to_requested_count(self, urlopen):
        payload = {"meta": {"count": 900, "next_cursor": "next"}, "results": [
            {"id": "https://openalex.org/W1", "title": "One"},
            {"id": "https://openalex.org/W2", "title": "Two"},
        ]}
        urlopen.return_value.__enter__.return_value = io.BytesIO(json.dumps(payload).encode())
        records, population = fetch(1, pause=0)
        self.assertEqual(len(records), 1)
        self.assertEqual(population, 900)
        query = parse_qs(urlparse(urlopen.call_args.args[0].full_url).query)
        self.assertEqual(query["per-page"], ["1"])

    @patch("pipelines.ingestion.openalex.urllib.request.urlopen")
    def test_failed_second_page_resumes_from_atomic_checkpoint(self, urlopen):
        first_page = {"meta": {"count": 2, "next_cursor": "cursor-2"}, "results": [
            {"id": "https://openalex.org/W1", "title": "One"},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "ingest.checkpoint.json"
            urlopen.side_effect = [
                _response(first_page),
                urllib.error.URLError("temporary failure"),
            ]
            with self.assertRaisesRegex(RuntimeError, "request failed"):
                fetch(2, retries=0, pause=0, checkpoint_path=checkpoint)

            self.assertTrue(checkpoint.exists())
            state = json.loads(checkpoint.read_text())
            self.assertEqual(state["next_cursor"], "cursor-2")
            self.assertEqual(len(state["records"]), 1)

            final_page = {"meta": {"count": 2, "next_cursor": "cursor-3"}, "results": [
                {"id": "https://openalex.org/W2", "title": "Two"},
            ]}
            urlopen.side_effect = [_response(final_page)]
            records, population = fetch(2, retries=0, pause=0, checkpoint_path=checkpoint)

            self.assertEqual([record["work_id"] for record in records], [
                "https://openalex.org/W1", "https://openalex.org/W2",
            ])
            self.assertEqual(population, 2)
            self.assertFalse(checkpoint.exists())
            query = parse_qs(urlparse(urlopen.call_args.args[0].full_url).query)
            self.assertEqual(query["cursor"], ["cursor-2"])

    @patch("pipelines.ingestion.openalex.urllib.request.urlopen")
    def test_malformed_source_pages_are_rejected_and_checkpoint_is_preserved(self, urlopen):
        malformed_pages = [
            [],
            {"meta": {}, "results": ["not a work"]},
            {"meta": {}, "results": [{"id": "W3", "primary_topic": "not an object"}]},
        ]
        for malformed in malformed_pages:
            with self.subTest(malformed=malformed), tempfile.TemporaryDirectory() as directory:
                checkpoint = Path(directory) / "checkpoint.json"
                urlopen.return_value = _response(malformed)
                with self.assertRaisesRegex(RuntimeError, "malformed (?:page|work)"):
                    fetch(1, retries=0, pause=0, checkpoint_path=checkpoint)
                self.assertTrue(checkpoint.exists())

    def test_checkpoint_rejects_a_different_requested_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "checkpoint.json"
            checkpoint.write_text(json.dumps({
                "version": 1, "requested_limit": 2, "records": [],
                "next_cursor": "*", "population_count": None,
            }))
            with self.assertRaisesRegex(ValueError, "requested limit is invalid"):
                fetch(1, checkpoint_path=checkpoint)


def _response(value):
    return type("ResponseContext", (), {
        "__enter__": lambda self: io.BytesIO(json.dumps(value).encode()),
        "__exit__": lambda self, *args: None,
    })()


if __name__ == "__main__":
    unittest.main()
