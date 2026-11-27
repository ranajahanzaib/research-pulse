import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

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


if __name__ == "__main__":
    unittest.main()
