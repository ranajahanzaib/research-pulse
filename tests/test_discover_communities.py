import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from pipelines.analytics.discover_communities import _lineage, cluster_work_graph, discover_communities
from pipelines.analytics.embed_papers import build_hnsw_indexes


class CommunityDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.works = {work_id: {"id": work_id} for work_id in ("a", "b", "c", "d")}
        self.vectors = {work_id: [1.0, 0.0] for work_id in self.works}
        self.neighbors = {"a": [("b", 0.92)], "b": [("a", 0.92)],
                          "c": [("d", 0.89)], "d": [("c", 0.89)]}

    def test_citations_bridge_embedding_neighborhoods_deterministically(self):
        citation_edges = {("b", "c")}
        result = cluster_work_graph(self.works, self.vectors, self.neighbors, citation_edges,
                                    min_similarity=0.7, citation_weight=0.75,
                                    max_community_size=10)
        communities, _, edge_scores, edge_types, edge_counts = result
        self.assertEqual(communities, [["a", "b", "c", "d"]])
        self.assertEqual(edge_types[("b", "c")], {"citation"})
        self.assertEqual(edge_types[("a", "b")], {"embedding"})
        self.assertEqual(edge_counts["community-" + hashlib.sha256(b"a\nb\nc\nd").hexdigest()[:16]]["citation"], 1)
        reversed_neighbors = {key: list(reversed(value)) for key, value in reversed(list(self.neighbors.items()))}
        repeated = cluster_work_graph(self.works, self.vectors, reversed_neighbors, citation_edges,
                                      min_similarity=0.7, citation_weight=0.75,
                                      max_community_size=10)
        self.assertEqual(repeated[0], communities)
        self.assertEqual(repeated[2], edge_scores)

    def test_size_cap_keeps_graph_partition_bounded(self):
        communities, *_ = cluster_work_graph(self.works, self.vectors, self.neighbors, {("b", "c")},
            min_similarity=0.7, citation_weight=0.75, max_community_size=3)
        self.assertEqual(communities, [["a", "b"], ["c", "d"]])

    def test_release_lineage_uses_jaccard_overlap_and_stable_parent(self):
        current = [{"id": "current", "member_ids": ["a", "b", "d"], "stability": {},
                    "lineage_parent_ids": []}]
        previous = {"release_id": "prior", "communities": [
            {"id": "prior-community", "lineage_id": "lineage-root", "member_ids": ["a", "b", "c", "d"]},
        ]}
        events, summary = _lineage(current, previous, threshold=0.5)
        self.assertEqual(current[0]["lineage_id"], "lineage-root")
        self.assertEqual(current[0]["stability"]["best_previous_jaccard"], 0.75)
        self.assertEqual(events[0]["type"], "continuation")
        self.assertEqual(summary["matched_communities"], 1)

    def test_first_release_starts_independent_lineage_ids(self):
        current = [{"id": "community-one", "member_ids": ["a", "b"]}]
        events, summary = _lineage(current, None, threshold=0.2)
        self.assertEqual(current[0]["lineage_id"], "lineage-one")
        self.assertEqual(events[0]["type"], "new")
        self.assertIsNone(summary["mean_best_jaccard"])

    def test_lineage_records_splits_and_merges(self):
        previous = {"release_id": "old", "communities": [
            {"id": "parent", "lineage_id": "lineage-parent", "member_ids": ["a", "b", "c", "d"]},
        ]}
        split = [
            {"id": "child-a", "member_ids": ["a", "b"], "stability": {}, "lineage_parent_ids": []},
            {"id": "child-b", "member_ids": ["c", "d"], "stability": {}, "lineage_parent_ids": []},
        ]
        events, _ = _lineage(split, previous, threshold=0.5)
        self.assertEqual({event["type"] for event in events}, {"split-continuation", "split-offshoot"})
        inherited = next(item for item in split if item["lineage_id"] == "lineage-parent")
        self.assertEqual(inherited["stability"]["best_previous_jaccard"], 0.5)

        prior_pair = {"release_id": "prior", "communities": [
            {"id": "p1", "lineage_id": "lineage-one", "member_ids": ["a", "b"]},
            {"id": "p2", "lineage_id": "lineage-two", "member_ids": ["c", "d"]},
        ]}
        merged = [{"id": "merged", "member_ids": ["a", "b", "c", "d"],
                   "stability": {}, "lineage_parent_ids": []}]
        events, _ = _lineage(merged, prior_pair, threshold=0.5)
        self.assertEqual(events[0]["type"], "merge")
        self.assertEqual(set(merged[0]["lineage_parent_ids"]), {"lineage-one", "lineage-two"})

    @unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("hnswlib"),
                         "optional index dependencies are not installed")
    def test_release_pipeline_uses_vectors_and_citation_edges_with_coverage(self):
        records = [
            {"id": "a", "title": "Paper A", "vector": [1.0, 0.0, 0.0], "primary_topic": "Taxonomy A"},
            {"id": "b", "title": "Paper B", "vector": [0.99, 0.1, 0.0], "primary_topic": "Taxonomy A"},
            {"id": "c", "title": "Paper C", "vector": [0.0, 1.0, 0.0], "primary_topic": "Taxonomy B"},
            {"id": "d", "title": "Paper D", "vector": [0.0, 0.99, 0.1], "primary_topic": "Taxonomy B"},
        ]
        import numpy as np

        for record in records:
            vector = np.asarray(record["vector"], dtype=np.float32)
            record["vector"] = (vector / np.linalg.norm(vector)).tolist()
        with tempfile.TemporaryDirectory() as directory:
            index_dir = Path(directory)
            build_hnsw_indexes(records, index_dir)
            vector_path = index_dir / "embeddings.jsonl"
            vector_header = {"release_id": "release-current", "model_id": "pinned-base",
                             "model_revision": "base-sha", "adapter_id": "pinned-adapter",
                             "adapter_revision": "adapter-sha"}
            with vector_path.open("w", encoding="utf-8") as stream:
                stream.write(json.dumps(vector_header) + "\n")
                for record in records:
                    stream.write(json.dumps({"id": record["id"], "vector": record["vector"]}) + "\n")
            manifest = {"release_id": "release-current", "model_id": "pinned-base",
                        "model_revision": "base-sha", "adapter_id": "pinned-adapter",
                        "adapter_revision": "adapter-sha", "artifacts": {
                            "embeddings.jsonl": {"sha256": hashlib.sha256(vector_path.read_bytes()).hexdigest()}}}
            (index_dir / "manifest.json").write_text(json.dumps(manifest))
            atlas = {"release_id": "release-current", "synthetic": True, "works": [
                {"id": "a", "title": "Paper A", "publication_year": 2020, "field": "Physics",
                 "primary_topic": "Taxonomy A", "referenced_works": []},
                {"id": "b", "title": "Paper B", "publication_year": 2021, "field": "Physics",
                 "primary_topic": "Taxonomy A", "referenced_works": ["c"]},
                {"id": "c", "title": "Paper C", "publication_year": 2020, "field": "Biology",
                 "primary_topic": "Taxonomy B", "referenced_works": []},
                {"id": "d", "title": "Paper D", "publication_year": 2021, "field": "Biology",
                 "primary_topic": "Taxonomy B", "referenced_works": []},
                {"id": "outside", "title": "Unindexed work", "referenced_works": []},
            ]}
            result = discover_communities(atlas, index_dir, neighbors=1, min_similarity=0.9,
                                         citation_weight=0.75, max_community_size=10, as_of_year=2025)
            self.assertEqual(result["coverage"]["release_works"], 5)
            self.assertEqual(result["coverage"]["embedded_works_in_release"], 4)
            self.assertEqual(result["coverage"]["citation_edges"], 1)
            self.assertEqual(len(result["communities"]), 1)
            community = result["communities"][0]
            self.assertEqual(community["label"], "Paper B")
            self.assertEqual({topic["name"] for topic in community["taxonomy_topics"]}, {"Taxonomy A", "Taxonomy B"})
            self.assertEqual(community["within_community_citation_edges"], 1)
            self.assertEqual(result["lineage_events"][0]["type"], "new")


if __name__ == "__main__":
    unittest.main()
