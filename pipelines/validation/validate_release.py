"""Validate atlas release invariants and optional artifact manifest checksums."""
import argparse
import hashlib
import json
import math
from pathlib import Path

SCHEMA_VERSION = "1.0.0"


def validate_release(path, manifest_path=None):
    path = Path(path)
    issues = []
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return {"valid": False, "path": str(path), "issues": [f"cannot read JSON release: {exc}"]}
    if not isinstance(data, dict):
        return {"valid": False, "path": str(path), "issues": ["release must be a JSON object"]}
    for key in ("release_id", "source", "corpus", "position_method", "notice"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            issues.append(f"{key} must be a non-empty string")
    if data.get("schema_version") != SCHEMA_VERSION:
        issues.append(f"schema_version must be {SCHEMA_VERSION}")
    if not isinstance(data.get("synthetic"), bool):
        issues.append("synthetic must be boolean")
    topics = data.get("topics")
    if not isinstance(topics, list):
        issues.append("topics must be an array")
        topics = []
    topic_ids, topic_names = set(), set()
    for index, topic in enumerate(topics):
        prefix = f"topics[{index}]"
        if not isinstance(topic, dict):
            issues.append(f"{prefix} must be an object"); continue
        for key in ("id", "name", "field"):
            if not isinstance(topic.get(key), str) or not topic[key].strip():
                issues.append(f"{prefix}.{key} must be a non-empty string")
        if topic.get("id") in topic_ids:
            issues.append(f"{prefix}.id is duplicated")
        topic_ids.add(topic.get("id"))
        if topic.get("name") in topic_names:
            issues.append(f"{prefix}.name is duplicated")
        topic_names.add(topic.get("name"))
        color = topic.get("color")
        if not isinstance(color, str) or len(color) != 7 or not color.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):
            issues.append(f"{prefix}.color must be a six-digit hex color")
        count = topic.get("papers")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            issues.append(f"{prefix}.papers must be a non-negative integer")
        share = topic.get("share")
        if share is not None and (not isinstance(share, (int, float)) or isinstance(share, bool) or not math.isfinite(share) or not 0 <= share <= 1):
            issues.append(f"{prefix}.share must be null or between 0 and 1")
        growth = topic.get("growth")
        if growth is not None and (not isinstance(growth, (int, float)) or isinstance(growth, bool) or not math.isfinite(growth)):
            issues.append(f"{prefix}.growth must be null or finite")
        for axis in ("x", "y"):
            coordinate = topic.get(axis)
            if not isinstance(coordinate, (int, float)) or isinstance(coordinate, bool) or not math.isfinite(coordinate) or not 0 <= coordinate <= 100:
                issues.append(f"{prefix}.{axis} must be finite and between 0 and 100")
        history = topic.get("history", [])
        if not isinstance(history, list):
            issues.append(f"{prefix}.history must be an array")
        else:
            years = []
            for history_index, row in enumerate(history):
                row_prefix = f"{prefix}.history[{history_index}]"
                if not isinstance(row, dict):
                    issues.append(f"{row_prefix} must be an object"); continue
                year, yearly_count, yearly_share = row.get("year"), row.get("papers"), row.get("release_share")
                if not isinstance(year, int) or isinstance(year, bool):
                    issues.append(f"{row_prefix}.year must be an integer")
                else:
                    years.append(year)
                if not isinstance(yearly_count, int) or isinstance(yearly_count, bool) or yearly_count < 0:
                    issues.append(f"{row_prefix}.papers must be a non-negative integer")
                if not isinstance(yearly_share, (int, float)) or isinstance(yearly_share, bool) or not math.isfinite(yearly_share) or not 0 <= yearly_share <= 1:
                    issues.append(f"{row_prefix}.release_share must be finite and between 0 and 1")
            if years != sorted(set(years)):
                issues.append(f"{prefix}.history years must be unique and ascending")

    coverage = data.get("coverage")
    if not isinstance(coverage, dict):
        issues.append("coverage must be an object")
    elif coverage.get("topics_in_atlas") != len(topics):
        issues.append("coverage.topics_in_atlas must match topics array length")
    if not isinstance(data.get("quality"), dict):
        issues.append("quality must be an object")
    works = data.get("works", [])
    if not isinstance(works, list):
        issues.append("works must be an array")
        works = []
    elif any(not isinstance(work, dict) for work in works):
        issues.append("every works entry must be an object")
    if manifest_path is None:
        candidate = path.with_suffix(path.suffix + ".manifest.json")
        manifest_path = candidate if candidate.exists() else None
    if manifest_path:
        try:
            manifest = json.loads(Path(manifest_path).read_text())
            payload = path.read_bytes()
            if manifest.get("bytes") != len(payload):
                issues.append("manifest byte size does not match release")
            if manifest.get("sha256") != hashlib.sha256(payload).hexdigest():
                issues.append("manifest SHA-256 does not match release")
            if manifest.get("release_id") != data.get("release_id"):
                issues.append("manifest release_id does not match release")
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(f"cannot validate manifest: {exc}")
    if isinstance(coverage, dict):
        if "works" in coverage and coverage["works"] != len(works):
            issues.append("coverage.works must match works array length")
        if "topics_total" in coverage and (not isinstance(coverage["topics_total"], int) or coverage["topics_total"] < len(topics)):
            issues.append("coverage.topics_total must be an integer at least as large as topics_in_atlas")
    return {"valid": not issues, "path": str(path), "release_id": data.get("release_id"),
            "synthetic": data.get("synthetic"), "topic_count": len(topics), "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    result = validate_release(args.release, args.manifest)
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
