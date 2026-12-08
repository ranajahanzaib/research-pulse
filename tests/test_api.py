import unittest
from apps.api.query import dispatch


class ApiQueryTests(unittest.TestCase):
    def setUp(self):
        self.data = {"release_id": "test", "source": "OpenAlex", "corpus": "Bounded test release", "synthetic": True, "citation_intelligence": {
            "edges": [{"source_id": "p1", "target_id": "p2"}], "citation_flows": [{"source_field": "Physics", "target_field": "Biology", "observed_reference_edges": 1}],
            "attention_gap": [{"topic": "Beta", "year": 2020, "publications": 2, "observed_incoming_citations": 1}],
            "coverage": {"observed_within_release_edges": 1}}, "topics": [
            {"id": "a", "name": "Alpha", "field": "Physics", "papers": 4, "growth": 0.5, "history": [{"year": 2020, "release_share": .5}]},
            {"id": "b", "name": "Beta", "field": "Biology", "papers": 2, "growth": None, "history": []},
        ], "works": [
            {"id": "p1", "title": "Alpha paper", "primary_topic": "Alpha", "referenced_works": ["p2"]},
            {"id": "p2", "title": "Beta paper", "primary_topic": "Beta", "referenced_works": []},
        ], "concepts": [{
            "id": "concept-1", "label": "quantum sensing", "documents": 4,
            "fields": ["Physics", "Biology"], "year_range": [2020, 2021],
            "adoption": [{"year": 2020, "field": "Physics", "works": 1, "cohort_works": 2, "share": .5}],
            "citation_flows": [{"source_field": "Physics", "target_field": "Biology", "observed_reference_edges": 2}],
            "related_concepts": [{"concept": "machine learning", "shared_abstracts": 3,
                                  "relationship_type": "inferred_abstract_co-mention"}],
            "representative_works": [{"id": "p1", "title": "Alpha paper", "year": 2020,
                                      "field": "Physics", "doi": None, "cited_by_count": 1}],
        }], "concept_coverage": {"abstracts_available": 6, "concepts_retained": 1}}

    def test_topic_search_and_cursor_pagination(self):
        first, status = dispatch("/api/v1/topics", {"q": ["a"], "limit": ["1"]}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(first["items"][0]["id"], "a")
        second, status = dispatch("/api/v1/topics", {"q": ["a"], "limit": ["1"], "cursor": [first["next_cursor"]]}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(len(second["items"]), 1)

    def test_paper_reference_and_topic_history_routes(self):
        body, status = dispatch("/api/v1/papers/p1/references", {}, self.data)
        self.assertEqual(status, 200); self.assertEqual(body["items"], ["p2"])
        body, status = dispatch("/api/v1/topics/a/history", {}, self.data)
        self.assertEqual(status, 200); self.assertEqual(body["items"][0]["year"], 2020)

    def test_citation_coverage_flows_attention_and_neighborhood_routes(self):
        coverage, status = dispatch("/api/v1/citations/coverage", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(coverage["coverage"]["observed_within_release_edges"], 1)
        flows, status = dispatch("/api/v1/citations/flows", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(flows["items"][0]["target_field"], "Biology")
        attention, status = dispatch("/api/v1/citations/attention-gap", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(attention["items"][0]["observed_incoming_citations"], 1)
        neighborhood, status = dispatch("/api/v1/papers/p1/neighborhood", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(neighborhood["items"][0]["target_id"], "p2")

    def test_invalid_page_size_is_rejected(self):
        body, status = dispatch("/api/v1/topics", {"limit": ["1000"]}, self.data)
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_pagination")

    def test_bounded_graph_neighborhood_and_parameter_validation(self):
        body, status = dispatch("/api/v1/graphs/neighborhood", {"id": ["p1"], "depth": ["1"], "limit": ["10"]}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(body["nodes"], ["p1", "p2"])
        self.assertEqual(len(body["edges"]), 1)
        body, status = dispatch("/api/v1/graphs/neighborhood", {"id": ["p1"], "depth": ["4"]}, self.data)
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_parameter")

    def test_oversized_query_parameter_is_rejected(self):
        body, status = dispatch("/api/v1/search", {"q": ["x" * 501]}, self.data)
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_parameter")

    def test_health_and_manifest_endpoints(self):
        health, status = dispatch("/api/v1/health", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["release_id"], "test")

        manifest, status = dispatch("/api/v1/atlas/manifest", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(manifest["release_id"], "test")
        self.assertTrue(manifest["synthetic"])

    def test_frontiers_ranking_by_growth(self):
        body, status = dispatch("/api/v1/frontiers", {"limit": ["10"]}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["id"], "a")
        self.assertEqual(body["items"][0]["growth"], 0.5)

    def test_global_search_for_topics_and_papers(self):
        body, status = dispatch("/api/v1/search", {"q": ["Alpha"]}, self.data)
        self.assertEqual(status, 200)
        types = {item["type"] for item in body["items"]}
        self.assertIn("topic", types)
        self.assertIn("paper", types)

    def test_concept_list_filters_by_search_and_field_with_coverage(self):
        body, status = dispatch("/api/v1/concepts", {"q": ["quantum"], "field": ["biology"], "limit": ["1"]}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(body["items"][0]["id"], "concept-1")
        self.assertEqual(body["coverage"]["concepts_retained"], 1)
        self.assertEqual(body["source"], "OpenAlex")

    def test_concept_detail_and_adoption_endpoint_keep_scope_metadata(self):
        body, status = dispatch("/api/v1/concepts/concept-1", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(body["concept"]["label"], "quantum sensing")
        body, status = dispatch("/api/v1/concepts/concept-1/adoption", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(body["items"][0]["share"], .5)
        self.assertIn("same field and publication year", body["denominator"])

    def test_citation_edges_and_inferred_relations_have_distinct_endpoints(self):
        citations, status = dispatch("/api/v1/concepts/concept-1/citations", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(citations["relation_type"], "observed_reference_list_edges_within_release")
        related, status = dispatch("/api/v1/concepts/concept-1/related", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(related["relation_type"], "inferred_same_abstract_co-mention")
        works, status = dispatch("/api/v1/concepts/concept-1/works", {}, self.data)
        self.assertEqual(status, 200)
        self.assertEqual(works["items"][0]["title"], "Alpha paper")

    def test_unknown_concept_returns_consistent_not_found(self):
        body, status = dispatch("/api/v1/concepts/missing", {}, self.data)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")

    def test_not_found_handling_for_unknown_topic_and_paper(self):
        body, status = dispatch("/api/v1/topics/nonexistent", {}, self.data)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")

        body, status = dispatch("/api/v1/papers/nonexistent", {}, self.data)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")


if __name__ == "__main__":
    unittest.main()
