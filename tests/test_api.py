import unittest
from apps.api.query import dispatch


class ApiQueryTests(unittest.TestCase):
    def setUp(self):
        self.data = {"release_id": "test", "synthetic": True, "topics": [
            {"id": "a", "name": "Alpha", "field": "Physics", "papers": 4, "growth": 0.5, "history": [{"year": 2020, "release_share": .5}]},
            {"id": "b", "name": "Beta", "field": "Biology", "papers": 2, "growth": None, "history": []},
        ], "works": [
            {"id": "p1", "title": "Alpha paper", "primary_topic": "Alpha", "referenced_works": ["p2"]},
            {"id": "p2", "title": "Beta paper", "primary_topic": "Beta", "referenced_works": []},
        ]}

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

    def test_invalid_page_size_is_rejected(self):
        body, status = dispatch("/api/v1/topics", {"limit": ["1000"]}, self.data)
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_pagination")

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

    def test_not_found_handling_for_unknown_topic_and_paper(self):
        body, status = dispatch("/api/v1/topics/nonexistent", {}, self.data)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")

        body, status = dispatch("/api/v1/papers/nonexistent", {}, self.data)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")


if __name__ == "__main__":
    unittest.main()
