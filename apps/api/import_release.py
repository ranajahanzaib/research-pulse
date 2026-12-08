"""Install or promote a validated release document in PostgreSQL."""
import argparse
import json
from pathlib import Path

try:
    from apps.api import repository
    from pipelines.validation.validate_release import validate_release
except ModuleNotFoundError:
    import repository
    from pipelines.validation.validate_release import validate_release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    validation = validate_release(args.release)
    if not validation["valid"]:
        parser.error("invalid release: " + "; ".join(validation["issues"]))
    document = json.loads(args.release.read_text(encoding="utf-8"))
    repository.migrate()
    repository.put_release(document)
    print(f"Published release {document['release_id']}")


if __name__ == "__main__":
    main()
