import json
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipelines.analytics.embed_papers import (
    _abstract_text,
    prepare_documents,
    run_embedding_pipeline,
    validate_embeddings,
)
from pipelines.analytics.query_embeddings import search_index


class EmbeddingPipelineTests(unittest.TestCase):
    def test_reconstructs_abstract_positions_and_tracks_exact_input(self):
        documents = prepare_documents({"works": [{
            "work_id": "work-1", "title": "A paper", "abstract_inverted_index": {
                "methods": [2], "new": [0], "work": [1]},
            "primary_topic": "Topic A", "field": "Physics",
        }]})
        self.assertEqual(_abstract_text({"abstract_inverted_index": {"methods": [2], "new": [0], "work": [1]}}), "new work methods")
        self.assertEqual(documents[0]["text"], "A paper [SEP] new work methods")
        self.assertEqual(len(documents[0]["input_sha256"]), 64)
        self.assertTrue(documents[0]["has_abstract"])

    def test_rejects_duplicate_ids_and_invalid_vectors(self):
        with self.assertRaisesRegex(ValueError, "duplicate work ID"):
            prepare_documents({"works": [{"work_id": "x", "title": "A"}, {"work_id": "x", "title": "B"}]})
        with self.assertRaisesRegex(ValueError, "L2 normalized"):
            validate_embeddings([[2.0, 0.0]], 1)
        with self.assertRaisesRegex(ValueError, "finite"):
            validate_embeddings([[float("nan")]], 1)

    def test_pipeline_resumes_matching_checkpoint_and_refuses_changed_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.json"
            out = root / "embeddings"
            source.write_text(json.dumps({"release_id": "test", "works": [
                {"work_id": "a", "title": "Paper A", "abstract": "alpha", "primary_topic": "Topic"},
                {"work_id": "b", "title": "Paper B", "abstract": "beta", "primary_topic": "Topic"},
            ]}))
            calls = 0

            def interrupted(texts):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise RuntimeError("interrupted")
                return [[1.0, 0.0] for _ in texts]

            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                run_embedding_pipeline(source, out, batch_size=1, checkpoint_every=1, encoder=interrupted)
            self.assertTrue((out / "embeddings.checkpoint.jsonl").exists())
            original_source = source.read_text()
            altered = json.loads(original_source)
            altered["works"][0]["abstract"] = "changed"
            source.write_text(json.dumps(altered))
            with self.assertRaisesRegex(ValueError, "does not match"):
                run_embedding_pipeline(source, out, batch_size=1, checkpoint_every=1,
                                       encoder=lambda texts: [[1.0, 0.0] for _ in texts])
            source.write_text(original_source)
            with (out / "embeddings.checkpoint.jsonl").open("a") as checkpoint:
                checkpoint.write('{"id":"truncated')
            def fake_indexes(records, index_dir):
                (Path(index_dir) / "papers.hnsw").write_bytes(b"test index")
                return {"index": "test"}

            with patch("pipelines.analytics.embed_papers.build_hnsw_indexes", side_effect=fake_indexes):
                result = run_embedding_pipeline(source, out, batch_size=1, checkpoint_every=1,
                                                encoder=lambda texts: [[1.0, 0.0] for _ in texts])
            self.assertEqual(result["quality"]["works_embedded"], 2)
            self.assertFalse((out / "embeddings.checkpoint.jsonl").exists())
            self.assertTrue((out / "embeddings.jsonl").exists())
            self.assertEqual(len(result["artifacts"]["papers.hnsw"]["sha256"]), 64)

            changed = json.loads(source.read_text())
            changed["works"][0]["abstract"] = "changed"
            source.write_text(json.dumps(changed))
            with self.assertRaises(FileExistsError):
                run_embedding_pipeline(source, out, encoder=lambda texts: [[1.0, 0.0] for _ in texts])

    def test_query_index_excludes_self_and_returns_cosine_scores(self):
        class Index:
            def knn_query(self, vectors, k):
                return [[2, 0, 1][:k]], [[0.0, 0.2, 0.6][:k]]

        labels = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
        results = search_index(Index(), [1.0, 0.0], labels, top_k=2, exclude_label=2)
        self.assertEqual([row["id"] for row in results], ["a", "b"])
        self.assertEqual(results[0]["cosine_similarity"], 0.8)

    @unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("hnswlib"),
                         "optional index dependencies are not installed")
    def test_builds_and_checks_paper_and_topic_hnsw_indexes(self):
        from pipelines.analytics.embed_papers import build_hnsw_indexes

        records = [
            {"id": "a", "title": "Alpha", "vector": [1.0, 0.0, 0.0], "primary_topic": "Topic A"},
            {"id": "b", "title": "Beta", "vector": [0.0, 1.0, 0.0], "primary_topic": "Topic A"},
            {"id": "c", "title": "Gamma", "vector": [0.0, 0.0, 1.0], "primary_topic": "Topic B"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            result = build_hnsw_indexes(records, directory)
            self.assertEqual(result["paper_index_count"], 3)
            self.assertEqual(result["topic_index_count"], 2)
            self.assertTrue((Path(directory) / "papers.hnsw").exists())
            self.assertTrue((Path(directory) / "topics.hnsw").exists())
            labels = json.loads((Path(directory) / "paper_labels.json").read_text())
            self.assertEqual([record["id"] for record in labels], ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
