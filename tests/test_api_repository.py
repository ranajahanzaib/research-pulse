import os
import unittest

from apps.api import repository


@unittest.skipUnless(os.environ.get("ATLAS_DATABASE_URL"), "PostgreSQL service not configured")
class ApiRepositoryTests(unittest.TestCase):
    def test_release_storage_and_immutable_identity(self):
        repository.migrate()
        document = {"release_id": "repository-integration-test", "topics": [{"id": "t1"}]}
        repository.put_release(document)
        self.assertEqual(repository.get_release(document["release_id"]), document)
        with self.assertRaises(ValueError):
            repository.put_release({"release_id": document["release_id"], "topics": []})
        self.assertEqual(repository.get_release("missing-release"), None)


if __name__ == "__main__":
    unittest.main()
