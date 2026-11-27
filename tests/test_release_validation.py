import json
import tempfile
import unittest
from pathlib import Path

from pipelines.analytics.build_atlas_release import write_release
from pipelines.validation.validate_release import validate_release


ROOT = Path(__file__).resolve().parents[1]


class ReleaseValidationTests(unittest.TestCase):
    def test_bundled_fixture_is_schema_consistent(self):
        result = validate_release(ROOT / "datasets/fixtures/atlas.json")
        self.assertTrue(result["valid"], result["issues"])
        self.assertTrue(result["synthetic"])

    def test_rejects_invalid_coordinates(self):
        data = json.loads((ROOT / "datasets/fixtures/atlas.json").read_text())
        data["topics"][0]["x"] = 101
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text(json.dumps(data))
            result = validate_release(path)
        self.assertFalse(result["valid"])
        self.assertTrue(any("x must be finite" in issue for issue in result["issues"]))

    def test_checks_release_manifest_digest(self):
        source = {"release_id": "synthetic", "synthetic": True, "works": []}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path, output_path = root / "source.json", root / "release.json"
            input_path.write_text(json.dumps(source))
            write_release(input_path, output_path)
            self.assertTrue(validate_release(output_path)["valid"])
            output_path.write_text(output_path.read_text() + " ")
            result = validate_release(output_path)
        self.assertFalse(result["valid"])
        self.assertIn("manifest byte size does not match release", result["issues"])


if __name__ == "__main__":
    unittest.main()
