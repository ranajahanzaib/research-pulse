import hashlib
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from pipelines.ingestion.pes2o_v3 import _save_checkpoint, main as pes2o_main, normalize_record, read_shard
from pipelines.ingestion.semantic_scholar import fetch, main as semantic_main, normalize_paper


def _response(value):
    return type("ResponseContext", (), {
        "__enter__": lambda self: io.BytesIO(json.dumps(value).encode()),
        "__exit__": lambda self, *args: None,
    })()


def _compress(value):
    payload = value.encode()
    try:
        from compression.zstd import compress
        return compress(payload)
    except ImportError:
        import zstandard
        return zstandard.ZstdCompressor().compress(payload)


def _pes2o_row(paper_id, created="2020-04-01"):
    return {"id": paper_id, "created": created, "added": "2024-01-01",
            "source": "s2ag", "version": "v3", "text": "This full text must not be retained."}


class SemanticScholarIngestionTests(unittest.TestCase):
    def test_normalizes_metadata_and_keeps_namespaced_source_identity(self):
        record = normalize_paper({
            "paperId": "abc123", "title": "Paper", "abstract": "Summary", "year": 2021,
            "publicationDate": "2021-05-01", "externalIds": {"DOI": "https://doi.org/10.1234/ABC"},
            "fieldsOfStudy": ["Biology"], "authors": [{"authorId": "a1", "name": "Author"}],
            "citationCount": 4, "referenceCount": 2, "openAccessPdf": {"url": "https://example.test/paper"},
        })
        self.assertEqual(record["work_id"], "S2:abc123")
        self.assertEqual(record["doi"], "10.1234/abc")
        self.assertIsNone(record["field"])
        self.assertEqual(record["fields_of_study"], ["Biology"])
        self.assertEqual(record["authors"][0]["name"], "Author")
        self.assertEqual(record["cited_by_count"], 4)
        self.assertTrue(record["is_open_access"])

    @patch("pipelines.ingestion.semantic_scholar.urllib.request.urlopen")
    def test_bulk_search_checkpoint_resumes_at_continuation_token(self, urlopen):
        first = {"total": 2, "token": "page-two", "data": [{"paperId": "one", "title": "One"}]}
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "semantic.checkpoint.json"
            urlopen.side_effect = [_response(first), urllib.error.URLError("temporary")]
            with self.assertRaisesRegex(RuntimeError, "request failed"):
                fetch("climate science", 2, retries=0, pause=0, checkpoint_path=checkpoint)
            state = json.loads(checkpoint.read_text())
            self.assertEqual(state["next_token"], "page-two")
            second = {"total": 2, "data": [{"paperId": "two", "title": "Two"}]}
            urlopen.side_effect = [_response(second)]
            records, total, _ = fetch("climate science", 2, retries=0, pause=0, checkpoint_path=checkpoint)
            self.assertEqual([item["work_id"] for item in records], ["S2:one", "S2:two"])
            self.assertEqual(total, 2)
            self.assertFalse(checkpoint.exists())
            self.assertIn("token=page-two", urlopen.call_args.args[0].full_url)

    def test_rejects_incomplete_or_invalid_source_records(self):
        with self.assertRaisesRegex(ValueError, "paperId"):
            normalize_paper({"title": "Missing ID"})
        with self.assertRaisesRegex(ValueError, "authors"):
            normalize_paper({"paperId": "x", "authors": "not-an-array"})
        with self.assertRaisesRegex(ValueError, "year"):
            normalize_paper({"paperId": "x", "year": "2020"})

    @patch("pipelines.ingestion.semantic_scholar.fetch")
    def test_cli_writes_query_scope_license_coverage_and_checksum(self, fetch_mock):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "semantic.json"
            record = normalize_paper({"paperId": "one", "title": "One", "year": 2020})
            fetch_mock.return_value = ([record], 3, "2026-12-01T00:00:00+00:00")
            with patch("sys.argv", ["semantic_scholar.py", "--query", "climate science",
                                     "--limit", "1", "--output", str(output)]):
                self.assertEqual(semantic_main(), 0)
            release = json.loads(output.read_text())
            manifest = json.loads(Path(str(output) + ".manifest.json").read_text())
            self.assertEqual(release["query"], "climate science")
            self.assertIsNone(release["source_revision"])
            self.assertEqual(release["coverage"]["works"], 1)
            self.assertIn("not a blanket open-data license", release["license"])
            self.assertEqual(manifest["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())


class Pes2oIngestionTests(unittest.TestCase):
    def _shard(self, path, rows):
        content = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        path.write_bytes(_compress(content.decode()))
        return content

    def test_normalizes_only_version_date_and_identifier_fields(self):
        record = normalize_record(_pes2o_row("paper-1"))
        self.assertEqual(record["work_id"], "S2:paper-1")
        self.assertEqual(record["publication_year"], 2020)
        self.assertNotIn("text", record)
        self.assertNotIn("text", record["source_record"])
        with self.assertRaisesRegex(ValueError, "V3"):
            normalize_record({**_pes2o_row("paper-2"), "version": "v2"})
        with self.assertRaisesRegex(ValueError, "created"):
            normalize_record({**_pes2o_row("paper-3"), "created": "20xx"})

    def test_streams_bounded_prefix_and_reports_its_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train-0000.zst"
            payload = self._shard(path, [_pes2o_row("one"), _pes2o_row("two"), _pes2o_row("three")])
            records, checksum, lines_read = read_shard(path, "636a503", 2)
            self.assertEqual([item["work_id"] for item in records], ["S2:one", "S2:two"])
            self.assertEqual(lines_read, 2)
            self.assertEqual(checksum, hashlib.sha256(payload.splitlines(keepends=True)[0] + payload.splitlines(keepends=True)[1]).hexdigest())

    def test_checkpoint_resume_revalidates_pinned_shard_and_rehashes_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train-0000.zst"
            payload = self._shard(path, [_pes2o_row("one"), _pes2o_row("two")])
            checkpoint = Path(directory) / "resume.json"
            stat = path.stat()
            first = normalize_record(_pes2o_row("one"))
            first["provenance"]["dataset_revision"] = "636a503"
            _save_checkpoint(checkpoint, path, "636a503", 2, stat, [first], 1)
            records, checksum, lines_read = read_shard(path, "636a503", 2, checkpoint)
            self.assertEqual([item["work_id"] for item in records], ["S2:one", "S2:two"])
            self.assertEqual(checksum, hashlib.sha256(payload).hexdigest())
            self.assertEqual(lines_read, 2)
            self.assertFalse(checkpoint.exists())

    def test_requires_immutable_revision_and_matching_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train-0000.zst"
            self._shard(path, [_pes2o_row("one")])
            with self.assertRaisesRegex(ValueError, "pinned"):
                read_shard(path, "main", 1)
            checkpoint = Path(directory) / "resume.json"
            _save_checkpoint(checkpoint, path, "636a503", 2, path.stat(), [], 0)
            with self.assertRaisesRegex(ValueError, "does not match"):
                read_shard(path, "636a503", 1, checkpoint)

    def test_cli_writes_pinned_metadata_only_release_and_source_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train-0000.zst"
            self._shard(path, [_pes2o_row("one")])
            output = Path(directory) / "pes2o.json"
            with patch("sys.argv", ["pes2o_v3.py", "--input", str(path), "--revision", "636a503",
                                     "--limit", "1", "--output", str(output)]):
                self.assertEqual(pes2o_main(), 0)
            release = json.loads(output.read_text())
            manifest = json.loads(Path(str(output) + ".manifest.json").read_text())
            self.assertEqual(release["source_revision"], "636a503")
            self.assertIn("metadata-only", release["corpus"])
            self.assertEqual(release["coverage"]["work_id"]["available"], 1)
            self.assertIsNone(release["works"][0]["source_record"].get("text"))
            self.assertIn("decompressed JSONL prefix", manifest["source_checksum_scope"])
            self.assertEqual(manifest["source_checksum"], hashlib.sha256(self._compressed_row(_pes2o_row("one"))).hexdigest())

    def _compressed_row(self, row):
        return json.dumps(row).encode() + b"\n"


if __name__ == "__main__":
    unittest.main()
