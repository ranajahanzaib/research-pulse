"""Generate a small reproducible atlas release for browser integration checks."""
import json
import sys
from pathlib import Path

from pipelines.analytics.build_atlas_release import write_release


def abstract_index(text):
    index = {}
    for position, word in enumerate(text.split()):
        index.setdefault(word, []).append(position)
    return index


def main():
    output = Path(sys.argv[1])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    output.with_suffix(output.suffix + ".manifest.json").unlink(missing_ok=True)
    source = output.with_name("e2e-source.json")
    source.write_text(json.dumps({
        "release_id": "browser-e2e",
        "source": "Synthetic browser integration corpus",
        "corpus": "Six deterministic works across two topics and fields",
        "synthetic": True,
        "works": [
            {"work_id": "e2e-a1", "title": "Alpha one", "publication_year": 2020, "primary_topic": "Alpha", "field": "Physics", "abstract_inverted_index": abstract_index("quantum sensing supports physics"), "referenced_works": ["e2e-b1"]},
            {"work_id": "e2e-a2", "title": "Alpha two", "publication_year": 2021, "primary_topic": "Alpha", "field": "Physics", "abstract_inverted_index": abstract_index("quantum sensing supports physics")},
            {"work_id": "e2e-a3", "title": "Alpha three", "publication_year": 2022, "primary_topic": "Alpha", "field": "Physics", "abstract_inverted_index": abstract_index("quantum sensing supports physics")},
            {"work_id": "e2e-b1", "title": "Beta one", "publication_year": 2020, "primary_topic": "Beta", "field": "Biology", "abstract_inverted_index": abstract_index("quantum sensing supports biology")},
            {"work_id": "e2e-b2", "title": "Beta two", "publication_year": 2021, "primary_topic": "Beta", "field": "Biology", "abstract_inverted_index": abstract_index("quantum sensing supports biology")},
            {"work_id": "e2e-b3", "title": "Beta three", "publication_year": 2022, "primary_topic": "Beta", "field": "Biology", "abstract_inverted_index": abstract_index("quantum sensing supports biology")},
        ],
    }), encoding="utf-8")
    release = write_release(source, output)
    source.unlink()
    manifest = json.loads(output.with_suffix(output.suffix + ".manifest.json").read_text(encoding="utf-8"))
    print(json.dumps({"release_id": release["release_id"], "sha256": manifest["sha256"], "path": str(output)}))


if __name__ == "__main__":
    main()
